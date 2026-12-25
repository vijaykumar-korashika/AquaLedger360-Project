from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.catalog.models import ShrimpGrade
from apps.core.models import BaseModel
from apps.inventory.models import Warehouse
from apps.parties.models import Customer


class SalesStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    CONFIRMED = "confirmed", "Confirmed"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"
    PACKED = "packed", "Packed"
    DISPATCHED = "dispatched", "Dispatched"
    DELIVERED = "delivered", "Delivered"


class SalesOrder(BaseModel):
    order_number = models.CharField(max_length=20, unique=True, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="sales_orders")
    order_date = models.DateField()
    status = models.CharField(max_length=20, choices=SalesStatus.choices,
                              default=SalesStatus.DRAFT)
    notes = models.TextField(blank=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    amount_paid = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    approval_reason = models.TextField(blank=True)
    auto_approved = models.BooleanField(default=False)
    status_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="+", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]),
                   models.Index(fields=["customer", "status"]),
                   models.Index(fields=["order_date"])]
        constraints = [
            models.CheckConstraint(condition=Q(total_amount__gte=0), name="so_total_non_negative"),
            models.CheckConstraint(condition=Q(amount_paid__gte=0), name="so_paid_non_negative"),
            models.CheckConstraint(condition=Q(amount_paid__lte=F("total_amount")),
                                   name="so_paid_within_total"),
        ]

    def __str__(self):
        return self.order_number


class SalesItem(BaseModel):
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="items")
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="+")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="+")
    quantity_kg = models.DecimalField(max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(Decimal("0.01"))])
    list_rate = models.DecimalField(max_digits=10, decimal_places=2)  # rate on the day
    rate_per_kg = models.DecimalField(max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(Decimal("0.01"))])
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "grade", "warehouse"],
                                    name="uniq_line_per_so"),
            models.CheckConstraint(condition=Q(quantity_kg__gt=0), name="so_item_qty_positive"),
            models.CheckConstraint(condition=Q(rate_per_kg__gt=0), name="so_item_rate_positive"),
        ]


class SalesStatusLog(BaseModel):
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")
    remark = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]