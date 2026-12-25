from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel


class ShrimpGrade(BaseModel):
    count_per_kg = models.PositiveSmallIntegerField(unique=True, validators=[MinValueValidator(1)])
    label = models.CharField(max_length=50, blank=True)
    is_active = models.BooleanField(default=True)
    reorder_level_kg = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))])  # 0 = no low-stock alert

    class Meta:
        ordering = ["count_per_kg"]

    def __str__(self):
        return f"Count {self.count_per_kg}"


class RateType(models.TextChoices):
    PURCHASE = "purchase", "Purchase"
    SELL = "sell", "Sell"


class DailyRate(BaseModel):
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="rates")
    rate_type = models.CharField(max_length=10, choices=RateType.choices)
    effective_date = models.DateField()
    rate_per_kg = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    set_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-effective_date"]
        constraints = [
            models.UniqueConstraint(fields=["grade", "rate_type", "effective_date"],
                                    name="uniq_rate_per_grade_type_date"),
            models.CheckConstraint(condition=Q(rate_per_kg__gt=0), name="rate_positive"),
        ]
        indexes = [models.Index(fields=["rate_type", "effective_date"])]