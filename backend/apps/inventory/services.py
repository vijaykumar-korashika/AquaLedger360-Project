from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.permissions import ensure_creator_or_owner
from apps.core.Execpetions import BusinessRuleError
from apps.core.sequences import next_code
from apps.purchasing.models import PurchaseOrder, PurchaseStatus
from .models import (AdjustmentDirection, AdjustmentReason, AdjustmentStatus, GoodsReceipt,
                     GoodsReceiptItem, MovementType, ReceiptStatus, StockAdjustment,
                     StockBalance, StockLedger, StockTransfer, StockTransferItem)

WASTAGE_REASONS = {AdjustmentReason.SPOILAGE, AdjustmentReason.DAMAGE}
DECREASE_ONLY_REASONS = WASTAGE_REASONS | {AdjustmentReason.WEIGHT_LOSS}


# ---------------------------------------------------------------- core stock engine

@transaction.atomic
def post_movement(*, warehouse, grade, quantity_kg, movement_type, user,
                  reference_type="", reference_id=None, remark=""):
    """The ONLY function allowed to change stock. quantity_kg is signed (+ in, - out)."""
    if quantity_kg == 0:
        raise BusinessRuleError("Movement quantity cannot be zero.")
    balance, _ = (StockBalance.objects.select_for_update()
                  .get_or_create(warehouse=warehouse, grade=grade))
    new_quantity = balance.quantity_kg + quantity_kg
    if new_quantity < 0:
        raise BusinessRuleError(
            f"Insufficient stock of {grade} in {warehouse.name}: "
            f"available {balance.quantity_kg} kg, requested {-quantity_kg} kg."
        )
    if new_quantity < balance.reserved_kg:
        raise BusinessRuleError(
            f"Only {balance.quantity_kg - balance.reserved_kg} kg of {grade} in "
            f"{warehouse.name} is free; {balance.reserved_kg} kg is reserved for customer orders."
        )
    balance.quantity_kg = new_quantity
    balance.save(update_fields=["quantity_kg", "updated_at"])
    return StockLedger.objects.create(
        warehouse=warehouse, grade=grade, movement_type=movement_type,
        quantity_kg=quantity_kg, balance_after=new_quantity,
        reference_type=reference_type, reference_id=reference_id,
        remark=remark, created_by=user,
    )


@transaction.atomic
def reserve_stock(*, warehouse, grade, quantity_kg):
    balance, _ = (StockBalance.objects.select_for_update()
                  .get_or_create(warehouse=warehouse, grade=grade))
    available = balance.quantity_kg - balance.reserved_kg
    if quantity_kg > available:
        raise BusinessRuleError(
            f"Insufficient available stock of {grade} in {warehouse.name}: "
            f"available {available} kg, requested {quantity_kg} kg.")
    balance.reserved_kg += quantity_kg
    balance.save(update_fields=["reserved_kg", "updated_at"])


@transaction.atomic
def release_stock(*, warehouse, grade, quantity_kg):
    balance = StockBalance.objects.select_for_update().get(warehouse=warehouse, grade=grade)
    if quantity_kg > balance.reserved_kg:
        raise BusinessRuleError("Reservation mismatch: cannot release more than is reserved.")
    balance.reserved_kg -= quantity_kg
    balance.save(update_fields=["reserved_kg", "updated_at"])


def _lock_balances(pairs):
    """Lock stock rows in one fixed order so concurrent transfers cannot deadlock."""
    for warehouse_id, grade_id in sorted(set(pairs)):
        StockBalance.objects.select_for_update().get_or_create(
            warehouse_id=warehouse_id, grade_id=grade_id)


# ---------------------------------------------------------------- goods receiving

@transaction.atomic
def receive_goods(*, user, purchase_order, warehouse, received_date, items,
                  batch_no="", notes=""):
    # Lock order: purchase order first, then stock rows sorted by grade id.
    order = PurchaseOrder.objects.select_for_update().get(pk=purchase_order.pk)
    if order.status != PurchaseStatus.APPROVED:
        raise BusinessRuleError("Goods can be received only against an approved purchase order.")
    if not warehouse.is_active:
        raise BusinessRuleError("This warehouse is inactive.")
    if received_date < order.purchase_date:
        raise BusinessRuleError("Received date cannot be before the purchase date.")

    ordered = {i.grade_id: i.quantity_kg for i in order.items.all()}
    tolerance = Decimal(settings.RECEIPT_TOLERANCE_PERCENT) / 100
    for item in items:
        grade = item["grade"]
        if grade.id not in ordered:
            raise BusinessRuleError(f"{grade} is not part of {order.po_number}.")
        already = (GoodsReceiptItem.objects
                   .filter(receipt__purchase_order=order, receipt__status=ReceiptStatus.POSTED,
                           grade=grade)
                   .aggregate(total=Sum("received_kg"))["total"] or Decimal("0"))
        limit = ordered[grade.id] * (1 + tolerance)
        if already + item["received_kg"] > limit:
            raise BusinessRuleError(
                f"{grade}: receiving {item['received_kg']} kg would exceed the ordered "
                f"{ordered[grade.id]} kg (+{settings.RECEIPT_TOLERANCE_PERCENT}% tolerance). "
                f"Already received: {already} kg."
            )

    receipt = GoodsReceipt.objects.create(
        grn_number=next_code("GRN"), purchase_order=order, warehouse=warehouse,
        received_date=received_date, batch_no=batch_no, notes=notes, received_by=user,
    )
    for item in sorted(items, key=lambda i: i["grade"].id):
        rejected = item.get("rejected_kg", Decimal("0"))
        accepted = item["received_kg"] - rejected
        GoodsReceiptItem.objects.create(
            receipt=receipt, grade=item["grade"], received_kg=item["received_kg"],
            rejected_kg=rejected, accepted_kg=accepted,
        )
        if accepted > 0:
            post_movement(
                warehouse=warehouse, grade=item["grade"], quantity_kg=accepted,
                movement_type=MovementType.PURCHASE_RECEIPT, user=user,
                reference_type="goods_receipt", reference_id=receipt.id,
                remark=f"{receipt.grn_number} against {order.po_number}",
            )
    return receipt



@transaction.atomic
def cancel_goods_receipt(receipt, user, reason):
    # Lock the goods receipt.
    receipt = (
        GoodsReceipt.objects
        .select_for_update()
        .get(pk=receipt.pk)
    )

    if receipt.status != ReceiptStatus.POSTED:
        raise BusinessRuleError(
            "Only posted receipts can be cancelled."
        )

    # Lock the associated purchase order.
    order = (
        PurchaseOrder.objects
        .select_for_update()
        .get(pk=receipt.purchase_order_id)
    )

    # Prevent receipt cancellation when payments exist.
    if order.amount_paid > 0:
        raise BusinessRuleError(
            "Payments have been made against this purchase order. "
            "Reverse them before cancelling the receipt."
        )

    # Reverse accepted stock quantities.
    for item in (
        receipt.items
        .select_related("grade")
        .order_by("grade_id")
    ):
        if item.accepted_kg > 0:
            post_movement(
                warehouse=receipt.warehouse,
                grade=item.grade,
                quantity_kg=-item.accepted_kg,
                movement_type=MovementType.RECEIPT_REVERSAL,
                user=user,
                reference_type="goods_receipt",
                reference_id=receipt.id,
                remark=(
                    f"Reversal of {receipt.grn_number}: {reason}"
                ),
            )

    # Update receipt status.
    receipt.status = ReceiptStatus.CANCELLED
    receipt.cancel_reason = reason
    receipt.cancelled_by = user
    receipt.cancelled_at = timezone.now()

    receipt.save(
        update_fields=[
            "status",
            "cancel_reason",
            "cancelled_by",
            "cancelled_at",
        ]
    )

    return receipt



# ---------------------------------------------------------------- transfers

@transaction.atomic
def create_transfer(*, user, from_warehouse, to_warehouse, transfer_date, items, notes=""):
    if from_warehouse.id == to_warehouse.id:
        raise BusinessRuleError("Source and destination warehouses must be different.")
    for warehouse in (from_warehouse, to_warehouse):
        if not warehouse.is_active:
            raise BusinessRuleError(f"{warehouse.name} is inactive.")

    _lock_balances([(wh.id, item["grade"].id)
                    for wh in (from_warehouse, to_warehouse) for item in items])

    transfer = StockTransfer.objects.create(
        transfer_number=next_code("TRF"), from_warehouse=from_warehouse,
        to_warehouse=to_warehouse, transfer_date=transfer_date, notes=notes, created_by=user)

    for item in sorted(items, key=lambda i: i["grade"].id):
        StockTransferItem.objects.create(
            transfer=transfer, grade=item["grade"], quantity_kg=item["quantity_kg"])
        common = dict(grade=item["grade"], user=user,
                      reference_type="stock_transfer", reference_id=transfer.id)
        post_movement(warehouse=from_warehouse, quantity_kg=-item["quantity_kg"],
                      movement_type=MovementType.TRANSFER_OUT,
                      remark=f"{transfer.transfer_number} to {to_warehouse.name}", **common)
        post_movement(warehouse=to_warehouse, quantity_kg=item["quantity_kg"],
                      movement_type=MovementType.TRANSFER_IN,
                      remark=f"{transfer.transfer_number} from {from_warehouse.name}", **common)
    return transfer


# ---------------------------------------------------------------- adjustments and wastage

@transaction.atomic
def create_adjustment(*, user, warehouse, grade, direction, reason, quantity_kg, remark):
    if not warehouse.is_active:
        raise BusinessRuleError("This warehouse is inactive.")
    if direction == AdjustmentDirection.IN and reason in DECREASE_ONLY_REASONS:
        raise BusinessRuleError("This reason applies to stock decreases only.")
    return StockAdjustment.objects.create(
        adjustment_number=next_code("ADJ"), warehouse=warehouse, grade=grade,
        direction=direction, reason=reason, quantity_kg=quantity_kg,
        remark=remark, created_by=user)


@transaction.atomic
def approve_adjustment(adjustment, user):
    adj = StockAdjustment.objects.select_for_update().get(pk=adjustment.pk)
    if adj.status != AdjustmentStatus.PENDING:
        raise BusinessRuleError("Only pending adjustments can be approved.")
    if adj.direction == AdjustmentDirection.IN:
        quantity, movement = adj.quantity_kg, MovementType.ADJUSTMENT_IN
    else:
        quantity = -adj.quantity_kg
        movement = (MovementType.WASTAGE if adj.reason in WASTAGE_REASONS
                    else MovementType.ADJUSTMENT_OUT)
    # Raises (and leaves the request pending) if a decrease exceeds free stock.
    post_movement(
        warehouse=adj.warehouse, grade=adj.grade, quantity_kg=quantity,
        movement_type=movement, user=user, reference_type="stock_adjustment",
        reference_id=adj.id,
        remark=f"{adj.adjustment_number}: {adj.get_reason_display()} - {adj.remark}")
    adj.status = AdjustmentStatus.APPROVED
    adj.decided_by = user
    adj.decided_at = timezone.now()
    adj.save()
    return adj


@transaction.atomic
def reject_adjustment(adjustment, user, reason):
    adj = StockAdjustment.objects.select_for_update().get(pk=adjustment.pk)
    if adj.status != AdjustmentStatus.PENDING:
        raise BusinessRuleError("Only pending adjustments can be rejected.")
    adj.status = AdjustmentStatus.REJECTED
    adj.decided_by, adj.decided_at, adj.decision_note = user, timezone.now(), reason
    adj.save()
    return adj


@transaction.atomic
def cancel_adjustment(adjustment, user, reason):
    adj = StockAdjustment.objects.select_for_update().get(pk=adjustment.pk)
    ensure_creator_or_owner(adj, user)
    if adj.status != AdjustmentStatus.PENDING:
        raise BusinessRuleError("Only pending adjustments can be cancelled.")
    adj.status = AdjustmentStatus.CANCELLED
    adj.decided_by, adj.decided_at, adj.decision_note = user, timezone.now(), reason
    adj.save()
    return adj