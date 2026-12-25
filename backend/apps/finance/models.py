from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel
from apps.parties.models import Customer, Farmer
from apps.purchasing.models import PurchaseOrder
from apps.sales.models import SalesOrder


class PaymentDirection(models.TextChoices):
    RECEIPT = "receipt", "Receipt from customer"
    PAYMENT = "payment", "Payment to farmer"


class PaymentMode(models.TextChoices):
    CASH = "cash", "Cash"
    UPI = "upi", "UPI"
    BANK_TRANSFER = "bank_transfer", "Bank transfer"
    CHEQUE = "cheque", "Cheque"


class PaymentStatus(models.TextChoices):
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    POSTED = "posted", "Posted"
    REJECTED = "rejected", "Rejected"
    REVERSED = "reversed", "Reversed"


class Payment(BaseModel):
    payment_number = models.CharField(max_length=20, unique=True, editable=False)
    direction = models.CharField(max_length=10, choices=PaymentDirection.choices)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="payments")
    farmer = models.ForeignKey(Farmer, on_delete=models.PROTECT, null=True, blank=True,
                               related_name="payments")
    amount = models.DecimalField(max_digits=14, decimal_places=2,
                                 validators=[MinValueValidator(Decimal("0.01"))])
    mode = models.CharField(max_length=15, choices=PaymentMode.choices)
    reference_no = models.CharField(max_length=60, blank=True)  # UPI ref, UTR, cheque number
    payment_date = models.DateField()
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=PaymentStatus.choices,
                              default=PaymentStatus.POSTED)
    status_reason = models.TextField(blank=True)  # rejection or reversal reason
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="+", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="+", null=True, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]), models.Index(fields=["payment_date"]),
                   models.Index(fields=["direction", "status"])]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive"),
            models.CheckConstraint(
                condition=(Q(direction="receipt", customer__isnull=False, farmer__isnull=True)
                           | Q(direction="payment", farmer__isnull=False, customer__isnull=True)),
                name="payment_party_matches_direction"),
            models.CheckConstraint(condition=Q(mode="cash") | ~Q(reference_no=""),
                                   name="non_cash_needs_reference"),
        ]

    def __str__(self):
        return self.payment_number


class PaymentAllocation(BaseModel):
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="allocations")
    sales_order = models.ForeignKey(SalesOrder, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="payment_allocations")
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, null=True,
                                       blank=True, related_name="payment_allocations")
    amount = models.DecimalField(max_digits=14, decimal_places=2,
                                 validators=[MinValueValidator(Decimal("0.01"))])

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(Q(sales_order__isnull=False, purchase_order__isnull=True)
                           | Q(sales_order__isnull=True, purchase_order__isnull=False)),
                name="allocation_targets_one_order"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="allocation_amount_positive"),
        ]