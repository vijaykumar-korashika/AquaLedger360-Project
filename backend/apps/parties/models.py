from decimal import Decimal
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from apps.core.models import BaseModel
from apps.core.sequences import next_code

phone_validator = RegexValidator(r"^[6-9]\d{9}$", "Enter a valid 10-digit mobile number.")
gstin_validator = RegexValidator(
    r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", "Enter a valid GSTIN."
)


class Farmer(BaseModel):
    code = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=10, unique=True, validators=[phone_validator])
    village = models.CharField(max_length=120)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["name"])]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code("FRM")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} {self.name}"


class Customer(BaseModel):
    class CustomerType(models.TextChoices):
        WHOLESALE = "wholesale", "Wholesale"
        RETAIL = "retail", "Retail"

    code = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=10, unique=True, validators=[phone_validator])
    customer_type = models.CharField(max_length=20, choices=CustomerType.choices)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    gst_number = models.CharField(max_length=15, blank=True, validators=[gstin_validator])
    credit_limit = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["name"]), models.Index(fields=["customer_type"])]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code("CUS")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} {self.name}"