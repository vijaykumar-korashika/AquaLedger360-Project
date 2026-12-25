from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from decimal import Decimal

from apps.catalog.models import ShrimpGrade
from apps.core.models import BaseModel
from apps.parties.models import Farmer


class PurchaseStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"


class PurchaseOrder(BaseModel):
    po_number = models.CharField(max_length=20, unique=True, editable=False)
    farmer = models.ForeignKey(Farmer, on_delete=models.PROTECT, related_name="purchase_orders")
    purchase_date = models.DateField()
    status = models.CharField(max_length=20, choices=PurchaseStatus.choices,
                              default=PurchaseStatus.DRAFT)
    notes = models.TextField(blank=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    auto_approved = models.BooleanField(default=False)
    status_reason = models.TextField(blank=True)  # rejection or cancellation reason
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="+", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["purchase_date"]),
            models.Index(fields=["farmer", "purchase_date"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(total_amount__gte=0), name="po_total_non_negative"),
        ]

    def __str__(self):
        return self.po_number


class PurchaseItem(BaseModel):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="+")
    quantity_kg = models.DecimalField(max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(Decimal("0.01"))])
    rate_per_kg = models.DecimalField(max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(Decimal("0.01"))])
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "grade"], name="uniq_grade_per_po"),
            models.CheckConstraint(condition=Q(quantity_kg__gt=0), name="po_item_qty_positive"),
            models.CheckConstraint(condition=Q(rate_per_kg__gt=0), name="po_item_rate_positive"),
        ]


class PurchaseStatusLog(BaseModel):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")
    remark = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]