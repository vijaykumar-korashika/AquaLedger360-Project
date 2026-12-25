from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from decimal import Decimal

from apps.catalog.models import ShrimpGrade
from apps.core.models import BaseModel
from apps.core.sequences import next_code
from apps.purchasing.models import PurchaseOrder


class WarehouseType(models.TextChoices):
    COLD_STORAGE = "cold_storage", "Cold storage"
    WAREHOUSE = "warehouse", "Warehouse"


class Warehouse(BaseModel):
    code = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=120, unique=True)
    warehouse_type = models.CharField(max_length=20, choices=WarehouseType.choices)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = next_code("WH")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class StockBalance(BaseModel):
    """Current stock per warehouse and grade. Changed only by services.post_movement()."""
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="balances")
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="+")
    quantity_kg = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    reserved_kg = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))

    @property
    def available_kg(self):
        return self.quantity_kg - self.reserved_kg

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["warehouse", "grade"], name="uniq_balance_wh_grade"),
            models.CheckConstraint(condition=Q(quantity_kg__gte=0), name="stock_never_negative"),
                        models.CheckConstraint(condition=Q(reserved_kg__gte=0), name="reserved_non_negative"),
            models.CheckConstraint(condition=Q(reserved_kg__lte=F("quantity_kg")),
                                   name="reserved_within_quantity"),
        ]


class MovementType(models.TextChoices):
    PURCHASE_RECEIPT = "purchase_receipt", "Purchase receipt"
    RECEIPT_REVERSAL = "receipt_reversal", "Receipt reversal"
    SALE_ISSUE = "sale_issue", "Sale issue"
    SALE_RETURN = "sale_return", "Sale return"
    TRANSFER_IN = "transfer_in", "Transfer in"
    TRANSFER_OUT = "transfer_out", "Transfer out"
    ADJUSTMENT_IN = "adjustment_in", "Adjustment in"
    ADJUSTMENT_OUT = "adjustment_out", "Adjustment out"
    WASTAGE = "wastage", "Wastage"


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, *args, **kwargs):
        raise NotImplementedError("Stock ledger rows are append-only.")

    def delete(self):
        raise NotImplementedError("Stock ledger rows are append-only.")


class StockLedger(BaseModel):
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="+")
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="+")
    movement_type = models.CharField(max_length=20, choices=MovementType.choices)
    quantity_kg = models.DecimalField(max_digits=12, decimal_places=2)  # signed: + in, - out
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    reference_type = models.CharField(max_length=30, blank=True)
    reference_id = models.UUIDField(null=True, blank=True)
    remark = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["warehouse", "grade", "created_at"]),
            models.Index(fields=["reference_type", "reference_id"]),
        ]
        constraints = [
            models.CheckConstraint(condition=~Q(quantity_kg=0), name="ledger_qty_non_zero"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise NotImplementedError("Stock ledger rows are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise NotImplementedError("Stock ledger rows are append-only.")


class ReceiptStatus(models.TextChoices):
    POSTED = "posted", "Posted"
    CANCELLED = "cancelled", "Cancelled"


class GoodsReceipt(BaseModel):
    grn_number = models.CharField(max_length=20, unique=True, editable=False)
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT,
                                       related_name="receipts")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="receipts")
    received_date = models.DateField()
    batch_no = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=ReceiptStatus.choices,
                              default=ReceiptStatus.POSTED)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="+")
    cancel_reason = models.TextField(blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name="+", null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["purchase_order", "status"]),
                   models.Index(fields=["received_date"])]


class GoodsReceiptItem(BaseModel):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="items")
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="+")
    received_kg = models.DecimalField(max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(Decimal("0.01"))])
    rejected_kg = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    accepted_kg = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["receipt", "grade"], name="uniq_grade_per_grn"),
            models.CheckConstraint(condition=Q(received_kg__gt=0), name="grn_received_positive"),
            models.CheckConstraint(condition=Q(rejected_kg__gte=0), name="grn_rejected_non_negative"),
            models.CheckConstraint(condition=Q(rejected_kg__lte=F("received_kg")),
                                   name="grn_rejected_within_received"),
        ]


class StockTransfer(BaseModel):
    transfer_number = models.CharField(max_length=20, unique=True, editable=False)
    from_warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT,
                                       related_name="transfers_out")
    to_warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT,
                                     related_name="transfers_in")
    transfer_date = models.DateField()
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["transfer_date"])]
        constraints = [
            models.CheckConstraint(condition=~Q(from_warehouse=F("to_warehouse")),
                                   name="transfer_different_warehouses"),
        ]


class StockTransferItem(BaseModel):
    transfer = models.ForeignKey(StockTransfer, on_delete=models.CASCADE, related_name="items")
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="+")
    quantity_kg = models.DecimalField(max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(Decimal("0.01"))])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["transfer", "grade"], name="uniq_grade_per_transfer"),
            models.CheckConstraint(condition=Q(quantity_kg__gt=0), name="transfer_qty_positive"),
        ]


class AdjustmentDirection(models.TextChoices):
    IN = "in", "Increase"
    OUT = "out", "Decrease"


class AdjustmentReason(models.TextChoices):
    STOCK_COUNT = "stock_count", "Stock count correction"
    WEIGHT_LOSS = "weight_loss", "Weight loss"
    SPOILAGE = "spoilage", "Spoilage"
    DAMAGE = "damage", "Damage"
    OTHER = "other", "Other"


class AdjustmentStatus(models.TextChoices):
    PENDING = "pending", "Pending approval"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"


class StockAdjustment(BaseModel):
    adjustment_number = models.CharField(max_length=20, unique=True, editable=False)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="adjustments")
    grade = models.ForeignKey(ShrimpGrade, on_delete=models.PROTECT, related_name="+")
    direction = models.CharField(max_length=3, choices=AdjustmentDirection.choices)
    reason = models.CharField(max_length=20, choices=AdjustmentReason.choices)
    quantity_kg = models.DecimalField(max_digits=10, decimal_places=2,
                                      validators=[MinValueValidator(Decimal("0.01"))])
    remark = models.TextField()
    status = models.CharField(max_length=10, choices=AdjustmentStatus.choices,
                              default=AdjustmentStatus.PENDING)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+")
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="+", null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)  # rejection or cancellation reason

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]), models.Index(fields=["warehouse", "grade"])]
        constraints = [
            models.CheckConstraint(condition=Q(quantity_kg__gt=0), name="adjustment_qty_positive"),
        ]