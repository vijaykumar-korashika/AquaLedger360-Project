from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import Role
from apps.accounts.permissions import user_permissions
from apps.catalog.models import DailyRate, RateType
from apps.core.Execpetions import BusinessRuleError
from apps.core.sequences import next_code
from .models import PurchaseItem, PurchaseOrder, PurchaseStatus, PurchaseStatusLog

S = PurchaseStatus

TRANSITIONS = {
    S.DRAFT: {S.PENDING_APPROVAL, S.APPROVED, S.CANCELLED},
    S.PENDING_APPROVAL: {S.APPROVED, S.REJECTED, S.CANCELLED},
    S.APPROVED: {S.CANCELLED},
    S.REJECTED: set(),
    S.CANCELLED: set(),
}


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _current_purchase_rate(grade, on_date):
    rate = (DailyRate.objects
            .filter(grade=grade, rate_type=RateType.PURCHASE, effective_date__lte=on_date)
            .order_by("-effective_date").first())
    if rate is None:
        raise BusinessRuleError(
            f"No purchase rate is set for {grade}. Enter a rate manually or ask the Owner to set one."
        )
    return rate.rate_per_kg


def _lock(order):
    return PurchaseOrder.objects.select_for_update().get(pk=order.pk)


def _log(order, from_status, to_status, user, remark=""):
    PurchaseStatusLog.objects.create(order=order, from_status=from_status,
                                     to_status=to_status, changed_by=user, remark=remark)


def _move(order, to_status, user, remark=""):
    if to_status not in TRANSITIONS[order.status]:
        raise BusinessRuleError(
            f"A {order.get_status_display().lower()} order cannot be moved to {to_status.replace('_', ' ')}."
        )
    previous = order.status
    order.status = to_status
    _log(order, previous, to_status, user, remark)


def _ensure_creator_or_owner(order, user):
    if order.created_by_id != user.id and user.role != Role.OWNER:
        raise PermissionDenied("Only the creator of this order can change it.")


def _replace_items(order, items_data):
    order.items.all().delete()
    rows, total = [], Decimal("0")
    for item in items_data:
        rate = item.get("rate_per_kg") or _current_purchase_rate(item["grade"], order.purchase_date)
        amount = _money(item["quantity_kg"] * rate)
        rows.append(PurchaseItem(order=order, grade=item["grade"],
                                 quantity_kg=item["quantity_kg"], rate_per_kg=rate, amount=amount))
        total += amount
    PurchaseItem.objects.bulk_create(rows)
    order.total_amount = total
    order.save(update_fields=["total_amount", "updated_at"])


@transaction.atomic
def create_purchase_order(*, user, farmer, purchase_date, items, notes=""):
    order = PurchaseOrder.objects.create(
        po_number=next_code("PO"), farmer=farmer, purchase_date=purchase_date,
        notes=notes, created_by=user,
    )
    _replace_items(order, items)
    _log(order, "", S.DRAFT, user, "Created")
    return order


@transaction.atomic
def update_purchase_order(order, *, user, **data):
    order = _lock(order)
    _ensure_creator_or_owner(order, user)
    if order.status != S.DRAFT:
        raise BusinessRuleError("Only draft orders can be edited.")
    for field in ("farmer", "purchase_date", "notes"):
        if field in data:
            setattr(order, field, data[field])
    order.save()
    if "items" in data:
        _replace_items(order, data["items"])
    return order


@transaction.atomic
def submit_order(order, user):
    order = _lock(order)
    _ensure_creator_or_owner(order, user)
    if order.status != S.DRAFT:
        raise BusinessRuleError("Only draft orders can be submitted.")
    if not order.items.exists():
        raise BusinessRuleError("Add at least one item before submitting.")
    limit = Decimal(settings.PURCHASE_APPROVAL_LIMIT)
    if order.total_amount <= limit:
        _move(order, S.APPROVED, user, "Auto-approved: within approval limit")
        order.auto_approved = True
        order.approved_at = timezone.now()
    else:
        _move(order, S.PENDING_APPROVAL, user, f"Above approval limit of {limit}")
    order.save()
    return order


@transaction.atomic
def approve_order(order, user):
    order = _lock(order)
    if order.status != S.PENDING_APPROVAL:
        raise BusinessRuleError("Only orders pending approval can be approved.")
    _move(order, S.APPROVED, user, "Approved")
    order.approved_by = user
    order.approved_at = timezone.now()
    order.save()
    return order


@transaction.atomic
def reject_order(order, user, reason):
    order = _lock(order)
    if order.status != S.PENDING_APPROVAL:
        raise BusinessRuleError("Only orders pending approval can be rejected.")
    _move(order, S.REJECTED, user, reason)
    order.status_reason = reason
    order.save()
    return order



@transaction.atomic
def cancel_order(order, user, reason):
    order = _lock(order)

    # 1. Check user permissions
    if order.status == S.DRAFT:
        _ensure_creator_or_owner(order, user)
    elif "purchase.approve" not in user_permissions(user):
        raise PermissionDenied(
            "Only an approver can cancel a submitted order."
        )

    # 2. Prevent cancellation if posted goods receipts exist
    if order.receipts.filter(status="posted").exists():
        raise BusinessRuleError(
            "This order has goods receipts. Cancel the receipts first."
        )

    # 3. Change purchase order status
    _move(order, S.CANCELLED, user, reason)

    # 4. Store cancellation reason
    order.status_reason = reason
    order.save()

    return order
