from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.Execpetions import BusinessRuleError
from apps.core.money import money
from apps.core.sequences import next_code
from apps.inventory.models import GoodsReceiptItem, ReceiptStatus
from apps.purchasing.models import PurchaseOrder, PurchaseStatus
from apps.sales.models import SalesOrder
from apps.sales.services import EXPOSURE_STATUSES
from .models import Payment, PaymentAllocation, PaymentDirection, PaymentStatus


# ---------------------------------------------------------------- helpers

def purchase_payable(order):
    """Value of accepted goods received against a purchase order, at the order's rates."""
    rates = {i.grade_id: i.rate_per_kg for i in order.items.all()}
    rows = (GoodsReceiptItem.objects
            .filter(receipt__purchase_order=order, receipt__status=ReceiptStatus.POSTED)
            .values("grade_id").order_by().annotate(kg=Sum("accepted_kg")))
    return sum((money(r["kg"] * rates[r["grade_id"]]) for r in rows), Decimal("0"))


def _label(order):
    return getattr(order, "order_number", None) or order.po_number


def _targets(payment):
    """Allocations plus their orders, locked in one fixed order (id) to avoid deadlocks."""
    allocations = list(payment.allocations.order_by("id"))
    if payment.direction == PaymentDirection.RECEIPT:
        model, ids = SalesOrder, [a.sales_order_id for a in allocations]
    else:
        model, ids = PurchaseOrder, [a.purchase_order_id for a in allocations]
    locked = {o.id: o for o in model.objects.select_for_update().filter(pk__in=ids).order_by("id")}
    return allocations, locked


def _order_for(payment, allocation, locked):
    order_id = (allocation.sales_order_id if payment.direction == PaymentDirection.RECEIPT
                else allocation.purchase_order_id)
    order = locked.get(order_id)
    if order is None:
        raise BusinessRuleError("An allocated order no longer exists.")
    return order


def _capacity(payment, order):
    """How much more can still be paid against this order."""
    if payment.direction == PaymentDirection.RECEIPT:
        if order.customer_id != payment.customer_id:
            raise BusinessRuleError(f"{_label(order)} does not belong to this customer.")
        if order.status not in EXPOSURE_STATUSES:
            raise BusinessRuleError(
                f"{_label(order)} is not open for payment (status: {order.get_status_display().lower()}).")
        return order.total_amount - order.amount_paid
    if order.farmer_id != payment.farmer_id:
        raise BusinessRuleError(f"{_label(order)} does not belong to this farmer.")
    if order.status != PurchaseStatus.APPROVED:
        raise BusinessRuleError(f"{_label(order)} is not an approved purchase order.")
    return purchase_payable(order) - order.amount_paid


def _settle(payment, *, apply):
    """Check every allocation against the order's balance; optionally add it to amount_paid."""
    allocations, locked = _targets(payment)
    for allocation in allocations:
        order = _order_for(payment, allocation, locked)
        capacity = _capacity(payment, order)
        if allocation.amount > capacity:
            raise BusinessRuleError(
                f"{_label(order)}: {allocation.amount} exceeds the outstanding balance of {capacity}.")
        if apply:
            order.amount_paid += allocation.amount
            order.save(update_fields=["amount_paid", "updated_at"])


# ---------------------------------------------------------------- payments

@transaction.atomic
def record_payment(*, user, amount, mode, payment_date, allocations, customer=None,
                   farmer=None, reference_no="", notes=""):
    if bool(customer) == bool(farmer):
        raise BusinessRuleError("A payment needs exactly one of customer or farmer.")
    direction = PaymentDirection.RECEIPT if customer else PaymentDirection.PAYMENT
    payment = Payment.objects.create(
        payment_number=next_code("RCT" if customer else "PAY"), direction=direction,
        customer=customer, farmer=farmer, amount=amount, mode=mode,
        reference_no=reference_no.strip(), payment_date=payment_date, notes=notes,
        recorded_by=user)

    model, field = ((SalesOrder, "sales_order") if customer else (PurchaseOrder, "purchase_order"))
    found = set(model.objects.filter(pk__in=[a["order"] for a in allocations])
                .values_list("id", flat=True))
    for allocation in allocations:
        if allocation["order"] not in found:
            raise BusinessRuleError("One of the allocated orders was not found.")
        PaymentAllocation.objects.create(
            payment=payment, amount=allocation["amount"],
            **{f"{field}_id": allocation["order"]})

    needs_approval = (direction == PaymentDirection.PAYMENT
                      and amount > Decimal(settings.FARMER_PAYMENT_APPROVAL_LIMIT))
    if needs_approval:
        _settle(payment, apply=False)          # validate now, apply on approval
        payment.status = PaymentStatus.PENDING_APPROVAL
    else:
        _settle(payment, apply=True)
        payment.status = PaymentStatus.POSTED
    payment.save()
    return payment


@transaction.atomic
def approve_payment(payment, user):
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status != PaymentStatus.PENDING_APPROVAL:
        raise BusinessRuleError("Only payments pending approval can be approved.")
    _settle(payment, apply=True)               # balances may have changed since recording
    payment.status = PaymentStatus.POSTED
    payment.approved_by, payment.approved_at = user, timezone.now()
    payment.save()
    return payment


@transaction.atomic
def reject_payment(payment, user, reason):
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status != PaymentStatus.PENDING_APPROVAL:
        raise BusinessRuleError("Only payments pending approval can be rejected.")
    payment.status = PaymentStatus.REJECTED
    payment.status_reason = reason
    payment.approved_by, payment.approved_at = user, timezone.now()
    payment.save()
    return payment


@transaction.atomic
def reverse_payment(payment, user, reason):
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status != PaymentStatus.POSTED:
        raise BusinessRuleError("Only posted payments can be reversed.")
    allocations, locked = _targets(payment)
    for allocation in allocations:
        order = _order_for(payment, allocation, locked)
        if allocation.amount > order.amount_paid:
            raise BusinessRuleError(f"{_label(order)}: paid amount is lower than this allocation.")
        order.amount_paid -= allocation.amount
        order.save(update_fields=["amount_paid", "updated_at"])
    payment.status = PaymentStatus.REVERSED
    payment.status_reason = reason
    payment.reversed_by, payment.reversed_at = user, timezone.now()
    payment.save()
    return payment


# ---------------------------------------------------------------- dues

def customer_dues():
    rows = (SalesOrder.objects.filter(status__in=EXPOSURE_STATUSES).order_by()
            .values("customer_id", "customer__code", "customer__name", "customer__credit_limit")
            .annotate(order_value=Sum("total_amount"), paid=Sum("amount_paid")))
    result = []
    for r in rows:
        outstanding = r["order_value"] - r["paid"]
        if outstanding > 0:
            limit = r["customer__credit_limit"]
            result.append({
                "customer": r["customer_id"], "code": r["customer__code"],
                "name": r["customer__name"], "credit_limit": limit,
                "order_value": r["order_value"], "paid": r["paid"], "outstanding": outstanding,
                "over_limit": limit > 0 and outstanding > limit})
    return sorted(result, key=lambda r: r["outstanding"], reverse=True)


def farmer_dues():
    orders = (PurchaseOrder.objects
              .filter(status=PurchaseStatus.APPROVED, receipts__status=ReceiptStatus.POSTED)
              .distinct().select_related("farmer"))
    totals = {}
    for order in orders:
        row = totals.setdefault(order.farmer_id, {
            "farmer": order.farmer_id, "code": order.farmer.code, "name": order.farmer.name,
            "payable": Decimal("0"), "paid": Decimal("0")})
        row["payable"] += purchase_payable(order)
        row["paid"] += order.amount_paid
    result = []
    for row in totals.values():
        row["balance"] = row["payable"] - row["paid"]
        if row["balance"] != 0:
            result.append(row)
    return sorted(result, key=lambda r: r["balance"], reverse=True)