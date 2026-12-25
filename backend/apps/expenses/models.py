from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel
from apps.finance.models import PaymentMode


class ExpenseStatus(models.TextChoices):
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"


class ExpenseCategory(BaseModel):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "expense categories"

    def __str__(self):
        return self.name


class Expense(BaseModel):
    expense_number = models.CharField(max_length=20, unique=True, editable=False)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT,
                                 related_name="expenses")
    amount = models.DecimalField(max_digits=12, decimal_places=2,
                                 validators=[MinValueValidator(Decimal("0.01"))])
    expense_date = models.DateField()
    description = models.CharField(max_length=300)
    mode = models.CharField(max_length=15, choices=PaymentMode.choices)
    reference_no = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=20, choices=ExpenseStatus.choices,
                              default=ExpenseStatus.PENDING_APPROVAL)
    auto_approved = models.BooleanField(default=False)
    status_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="+", null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]), models.Index(fields=["expense_date"]),
                   models.Index(fields=["category", "expense_date"])]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="expense_amount_positive"),
            models.CheckConstraint(condition=Q(mode="cash") | ~Q(reference_no=""),
                                   name="expense_non_cash_needs_reference"),
        ]

    def __str__(self):
        return self.expense_number