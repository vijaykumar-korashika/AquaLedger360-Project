from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel
from apps.sales.models import SalesOrder


class VehicleType(models.TextChoices):
    REFRIGERATED_TRUCK = "refrigerated_truck", "Refrigerated truck"
    INSULATED_VAN = "insulated_van", "Insulated van"
    OTHER = "other", "Other"


class Vehicle(BaseModel):
    registration_number = models.CharField(max_length=20, unique=True)
    vehicle_type = models.CharField(max_length=20, choices=VehicleType.choices)
    capacity_kg = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                      validators=[MinValueValidator(Decimal("1"))])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["registration_number"]

    def __str__(self):
        return self.registration_number


class DispatchStatus(models.TextChoices):
    PACKED = "packed", "Packed"
    DISPATCHED = "dispatched", "Dispatched"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"


class Dispatch(BaseModel):
    dispatch_number = models.CharField(max_length=20, unique=True, editable=False)
    order = models.ForeignKey(SalesOrder, on_delete=models.PROTECT, related_name="dispatches")
    status = models.CharField(max_length=12, choices=DispatchStatus.choices,
                              default=DispatchStatus.PACKED)
    box_count = models.PositiveSmallIntegerField()
    delivery_address = models.TextField()
    packing_notes = models.TextField(blank=True)
    packed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                  related_name="+")
    packed_at = models.DateTimeField(auto_now_add=True)

    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="dispatches")
    driver_name = models.CharField(max_length=100, blank=True)
    driver_phone = models.CharField(max_length=10, blank=True)
    dispatched_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                      related_name="+", null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)

    delivered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name="+", null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    received_by_name = models.CharField(max_length=100, blank=True)
    delivery_notes = models.TextField(blank=True)

    cancel_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]), models.Index(fields=["order"])]
        constraints = [
            models.UniqueConstraint(fields=["order"], condition=~Q(status="cancelled"),
                                    name="one_active_dispatch_per_order"),
            models.CheckConstraint(condition=Q(box_count__gt=0), name="dispatch_boxes_positive"),
            models.CheckConstraint(
                condition=Q(status__in=["packed", "cancelled"]) | Q(vehicle__isnull=False),
                name="shipped_dispatch_has_vehicle"),
        ]

    def __str__(self):
        return self.dispatch_number