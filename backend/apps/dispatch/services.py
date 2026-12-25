from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.Execpetions import BusinessRuleError
from apps.core.sequences import next_code
from apps.sales import services as sales_services
from .models import Dispatch, DispatchStatus


def _lock(dispatch):
    return Dispatch.objects.select_for_update().get(pk=dispatch.pk)


@transaction.atomic
def pack_order(*, user, order, box_count, delivery_address="", packing_notes=""):
    order = sales_services.mark_packed(order, user)  # locks the order; must be confirmed
    customer = order.customer
    address = delivery_address.strip() or ", ".join(
        part for part in (customer.address.strip(), customer.city.strip()) if part)
    if not address:
        raise BusinessRuleError("A delivery address is required.")
    return Dispatch.objects.create(
        dispatch_number=next_code("DSP"), order=order, box_count=box_count,
        delivery_address=address, packing_notes=packing_notes, packed_by=user)


@transaction.atomic
def ship_dispatch(dispatch, user, *, vehicle, driver_name, driver_phone):
    dispatch = _lock(dispatch)  # lock order: dispatch -> order -> stock rows
    if dispatch.status != DispatchStatus.PACKED:
        raise BusinessRuleError("Only packed dispatches can be dispatched.")
    if not vehicle.is_active:
        raise BusinessRuleError("This vehicle is inactive.")
    total_kg = dispatch.order.items.aggregate(t=Sum("quantity_kg"))["t"] or Decimal("0")
    if vehicle.capacity_kg is not None and total_kg > vehicle.capacity_kg:
        raise BusinessRuleError(
            f"Load of {total_kg} kg exceeds the vehicle capacity of {vehicle.capacity_kg} kg.")
    sales_services.ship_order(dispatch.order, user)  # payment rule + stock issue
    dispatch.status = DispatchStatus.DISPATCHED
    dispatch.vehicle = vehicle
    dispatch.driver_name = driver_name
    dispatch.driver_phone = driver_phone
    dispatch.dispatched_by = user
    dispatch.dispatched_at = timezone.now()
    dispatch.save()
    return dispatch


@transaction.atomic
def deliver_dispatch(dispatch, user, *, received_by_name, delivery_notes=""):
    dispatch = _lock(dispatch)
    if dispatch.status != DispatchStatus.DISPATCHED:
        raise BusinessRuleError("Only dispatched orders can be marked as delivered.")
    sales_services.mark_delivered(dispatch.order, user)
    dispatch.status = DispatchStatus.DELIVERED
    dispatch.received_by_name = received_by_name
    dispatch.delivery_notes = delivery_notes
    dispatch.delivered_by = user
    dispatch.delivered_at = timezone.now()
    dispatch.save()
    return dispatch


@transaction.atomic
def cancel_packing(dispatch, user, reason):
    dispatch = _lock(dispatch)
    if dispatch.status != DispatchStatus.PACKED:
        raise BusinessRuleError("Only packed dispatches can be cancelled.")
    sales_services.mark_unpacked(dispatch.order, user, reason)
    dispatch.status = DispatchStatus.CANCELLED
    dispatch.cancel_reason = reason
    dispatch.save()
    return dispatch