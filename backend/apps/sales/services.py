from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import DecimalField, F, Sum
from django.utils import timezone

from apps.accounts.permissions import ensure_creator_or_owner, user_permissions
from apps.catalog.models import DailyRate, RateType
from apps.core.Execpetions import BusinessRuleError
from apps.core.money import money
from apps.core.sequences import next_code
from apps.inventory.models import MovementType
from apps.inventory.services import post_movement, release_stock, reserve_stock
from apps.parties.models import Customer
from rest_framework.exceptions import PermissionDenied
from .models import SalesItem, SalesOrder, SalesStatus, SalesStatusLog

S = SalesStatus

# Statuses that count as unpaid exposure until payments clear them (Step 9).
EXPOSURE_STATUSES = (S.CONFIRMED, S.PACKED, S.DISPATCHED, S.DELIVERED)

TRANSITIONS = {
    S.DRAFT: {S.PENDING_APPROVAL, S.CONFIRMED, S.CANCELLED},
    S.PENDING_APPROVAL: {S.CONFIRMED, S.REJECTED, S.CANCELLED},
    S.CONFIRMED: {S.CANCELLED, S.PACKED},
    S.PACKED: {S.CONFIRMED, S.DISPATCHED},
    S.DISPATCHED: {S.DELIVERED},
    S.DELIVERED: set(),
    S.REJECTED: set(),
    S.CANCELLED: set(),
}


def _current_sell_rate(grade, on_date):
    rate = (DailyRate.objects
            .filter(grade=grade, rate_type=RateType.SELL, effective_date__lte=on_date)
            .order_by("-effective_date").first())
    if rate is None:
        raise BusinessRuleError(
            f"No selling rate is set for {grade}. Ask the Owner to set today's rate.")
    return rate.rate_per_kg


def customer_outstanding(customer):
    """Unpaid amount across the customer's confirmed orders."""
    total = (SalesOrder.objects.filter(customer=customer, status__in=EXPOSURE_STATUSES)
             .aggregate(t=Sum(F("total_amount") - F("amount_paid"), output_field=DecimalField()))["t"])
    return total or Decimal("0")


def _lock(order):
    return SalesOrder.objects.select_for_update().get(pk=order.pk)


def _lock_customer(customer_id):
    return Customer.objects.select_for_update().get(pk=customer_id)


def _log(order, from_status, to_status, user, remark=""):
    SalesStatusLog.objects.create(order=order, from_status=from_status, to_status=to_status,
                                  changed_by=user, remark=remark)


def _move(order, to_status, user, remark=""):
    if to_status not in TRANSITIONS[order.status]:
        raise BusinessRuleError(
            f"A {order.get_status_display().lower()} order cannot be moved to "
            f"{to_status.replace('_', ' ')}.")
    previous = order.status
    order.status = to_status
    _log(order, previous, to_status, user, remark)


def _lines_in_lock_order(order):
    # Same (warehouse, grade) ordering everywhere stock rows are locked.
    return sorted(order.items.select_related("grade", "warehouse"),
                  key=lambda i: (i.warehouse_id, i.grade_id))


def _confirm(order, user, remark):
    for item in _lines_in_lock_order(order):
        reserve_stock(warehouse=item.warehouse, grade=item.grade, quantity_kg=item.quantity_kg)
    _move(order, S.CONFIRMED, user, remark)


def _approval_reasons(order):
    reasons = []
    allowed_discount = Decimal(settings.SALES_MAX_DISCOUNT_PERCENT) / 100
    for item in order.items.select_related("grade"):
        floor = money(item.list_rate * (1 - allowed_discount))
        if item.rate_per_kg < floor:
            reasons.append(f"{item.grade}: rate {item.rate_per_kg} is below the allowed "
                           f"minimum {floor}")
    limit = order.customer.credit_limit
    if limit > 0:
        outstanding = customer_outstanding(order.customer)
        if outstanding + order.total_amount > limit:
            reasons.append(f"Credit limit exceeded: outstanding {outstanding} + this order "
                           f"{order.total_amount} is above the limit {limit}")
    return reasons


def _replace_items(order, items_data):
    order.items.all().delete()
    rows, total = [], Decimal("0")
    for item in items_data:
        list_rate = _current_sell_rate(item["grade"], order.order_date)
        rate = item.get("rate_per_kg") or list_rate
        amount = money(item["quantity_kg"] * rate)
        rows.append(SalesItem(order=order, grade=item["grade"], warehouse=item["warehouse"],
                              quantity_kg=item["quantity_kg"], list_rate=list_rate,
                              rate_per_kg=rate, amount=amount))
        total += amount
    SalesItem.objects.bulk_create(rows)
    order.total_amount = total
    order.save(update_fields=["total_amount", "updated_at"])


@transaction.atomic
def create_sales_order(*, user, customer, items, notes=""):
    order = SalesOrder.objects.create(
        order_number=next_code("SO"), customer=customer, order_date=timezone.localdate(),
        notes=notes, created_by=user)
    _replace_items(order, items)
    _log(order, "", S.DRAFT, user, "Created")
    return order


@transaction.atomic
def update_sales_order(order, *, user, **data):
    order = _lock(order)
    ensure_creator_or_owner(order, user)
    if order.status != S.DRAFT:
        raise BusinessRuleError("Only draft orders can be edited.")
    for field in ("customer", "notes"):
        if field in data:
            setattr(order, field, data[field])
    order.save()
    if "items" in data:
        _replace_items(order, data["items"])
    return order


@transaction.atomic
def submit_order(order, user):
    order = _lock(order)                 # lock order: order -> customer -> stock rows
    ensure_creator_or_owner(order, user)
    if order.status != S.DRAFT:
        raise BusinessRuleError("Only draft orders can be submitted.")
    if not order.items.exists():
        raise BusinessRuleError("Add at least one item before submitting.")
    order.customer = _lock_customer(order.customer_id)
    if not order.customer.is_active:
        raise BusinessRuleError("This customer is inactive.")
    reasons = _approval_reasons(order)
    if reasons:
        order.approval_reason = "; ".join(reasons)
        _move(order, S.PENDING_APPROVAL, user, order.approval_reason)
    else:
        _confirm(order, user, "Confirmed: within price and credit rules")
        order.auto_approved = True
        order.approved_at = timezone.now()
    order.save()
    return order


@transaction.atomic
def approve_order(order, user):
    order = _lock(order)
    if order.status != S.PENDING_APPROVAL:
        raise BusinessRuleError("Only orders pending approval can be approved.")
    _lock_customer(order.customer_id)
    # Raises (and leaves the order pending) if the stock is no longer available.
    _confirm(order, user, "Approved")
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
    if order.amount_paid > 0:
        raise BusinessRuleError(
            "This order has payments recorded. Reverse the payments before cancelling.")
    if order.status == S.DRAFT:
        ensure_creator_or_owner(order, user)
    elif "sales.approve" not in user_permissions(user):
        raise PermissionDenied("Only an approver can cancel a submitted order.")
    was_confirmed = order.status == S.CONFIRMED
    _move(order, S.CANCELLED, user, reason)
    if was_confirmed:
        for item in _lines_in_lock_order(order):
            release_stock(warehouse=item.warehouse, grade=item.grade,
                          quantity_kg=item.quantity_kg)
    order.status_reason = reason
    order.save()
    return order



@transaction.atomic
def mark_packed(order, user):
    order = _lock(order)
    _move(order, S.PACKED, user, "Packed for dispatch")
    order.save()
    return order


@transaction.atomic
def mark_unpacked(order, user, reason):
    order = _lock(order)
    _move(order, S.CONFIRMED, user, f"Packing cancelled: {reason}")
    order.save()
    return order


@transaction.atomic
def ship_order(order, user):
    """Stock leaves here: release the reservation and issue the stock together."""
    order = _lock(order)
    if order.status != S.PACKED:
        raise BusinessRuleError("Only packed orders can be dispatched.")
    if order.customer.credit_limit == 0 and order.amount_paid < order.total_amount:
        # Deliberately no amounts in this message: delivery staff must not see prices.
        raise BusinessRuleError("Cash customer: this order must be fully paid before dispatch.")
    for item in _lines_in_lock_order(order):
        release_stock(warehouse=item.warehouse, grade=item.grade, quantity_kg=item.quantity_kg)
        post_movement(
            warehouse=item.warehouse, grade=item.grade, quantity_kg=-item.quantity_kg,
            movement_type=MovementType.SALE_ISSUE, user=user,
            reference_type="sales_order", reference_id=order.id,
            remark=f"{order.order_number} dispatched")
    _move(order, S.DISPATCHED, user, "Dispatched")
    order.save()
    return order


@transaction.atomic
def mark_delivered(order, user):
    order = _lock(order)
    _move(order, S.DELIVERED, user, "Delivered")
    order.save()
    return order