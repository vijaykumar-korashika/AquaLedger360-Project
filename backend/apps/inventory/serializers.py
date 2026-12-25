from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from . import services
from .models import GoodsReceipt, GoodsReceiptItem, StockBalance, StockLedger, Warehouse
from .models import StockAdjustment, StockTransfer, StockTransferItem

class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ["id", "code", "name", "warehouse_type", "address", "is_active", "created_at"]
        read_only_fields = ["id", "code", "created_at"]


class StockBalanceSerializer(serializers.ModelSerializer):
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)
    available_kg = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = StockBalance
        fields = ["id", "warehouse", "warehouse_name", "grade", "grade_count",
                  "quantity_kg", "reserved_kg", "available_kg", "updated_at"]


class StockLedgerSerializer(serializers.ModelSerializer):
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = StockLedger
        fields = ["id", "warehouse", "warehouse_name", "grade", "grade_count",
                  "movement_type", "quantity_kg", "balance_after", "reference_type",
                  "reference_id", "remark", "created_by_name", "created_at"]


class GoodsReceiptItemSerializer(serializers.ModelSerializer):
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)
    received_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0.01"))
    rejected_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0"), required=False,
                                           default=Decimal("0"))

    class Meta:
        model = GoodsReceiptItem
        fields = ["id", "grade", "grade_count", "received_kg", "rejected_kg", "accepted_kg"]
        read_only_fields = ["id", "accepted_kg"]

    def validate_grade(self, grade):
        if not grade.is_active:
            raise serializers.ValidationError("This grade is inactive.")
        return grade

    def validate(self, attrs):
        if attrs.get("rejected_kg", Decimal("0")) > attrs["received_kg"]:
            raise serializers.ValidationError("Rejected quantity cannot exceed received quantity.")
        return attrs


class GoodsReceiptSerializer(serializers.ModelSerializer):
    items = GoodsReceiptItemSerializer(many=True)
    po_number = serializers.CharField(source="purchase_order.po_number", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    received_by_name = serializers.CharField(source="received_by.full_name", read_only=True)

    class Meta:
        model = GoodsReceipt
        fields = ["id", "grn_number", "purchase_order", "po_number", "warehouse",
                  "warehouse_name", "received_date", "batch_no", "notes", "status", "items",
                  "received_by", "received_by_name", "cancel_reason", "cancelled_at",
                  "created_at"]
        read_only_fields = ["id", "grn_number", "status", "received_by", "cancel_reason",
                            "cancelled_at", "created_at"]

    def validate_warehouse(self, warehouse):
        if not warehouse.is_active:
            raise serializers.ValidationError("This warehouse is inactive.")
        return warehouse

    def validate_received_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Received date cannot be in the future.")
        return value

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("At least one item is required.")
        grades = [i["grade"].id for i in items]
        if len(grades) != len(set(grades)):
            raise serializers.ValidationError("Each grade can appear only once per receipt.")
        return items

    def create(self, validated_data):
        return services.receive_goods(user=self.context["request"].user, **validated_data)




class StockTransferItemSerializer(serializers.ModelSerializer):
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)
    quantity_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0.01"))

    class Meta:
        model = StockTransferItem
        fields = ["id", "grade", "grade_count", "quantity_kg"]
        read_only_fields = ["id"]

    def validate_grade(self, grade):
        if not grade.is_active:
            raise serializers.ValidationError("This grade is inactive.")
        return grade


class StockTransferSerializer(serializers.ModelSerializer):
    items = StockTransferItemSerializer(many=True)
    from_warehouse_name = serializers.CharField(source="from_warehouse.name", read_only=True)
    to_warehouse_name = serializers.CharField(source="to_warehouse.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = StockTransfer
        fields = ["id", "transfer_number", "from_warehouse", "from_warehouse_name",
                  "to_warehouse", "to_warehouse_name", "transfer_date", "notes", "items",
                  "created_by", "created_by_name", "created_at"]
        read_only_fields = ["id", "transfer_number", "created_by", "created_at"]

    def validate_transfer_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Transfer date cannot be in the future.")
        return value

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("At least one item is required.")
        grades = [i["grade"].id for i in items]
        if len(grades) != len(set(grades)):
            raise serializers.ValidationError("Each grade can appear only once per transfer.")
        return items

    def create(self, validated_data):
        return services.create_transfer(user=self.context["request"].user, **validated_data)


class StockAdjustmentSerializer(serializers.ModelSerializer):
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)
    decided_by_name = serializers.CharField(source="decided_by.full_name",
                                            read_only=True, default=None)
    quantity_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0.01"))
    remark = serializers.CharField(min_length=5)

    class Meta:
        model = StockAdjustment
        fields = ["id", "adjustment_number", "warehouse", "warehouse_name", "grade",
                  "grade_count", "direction", "reason", "quantity_kg", "remark", "status",
                  "created_by", "created_by_name", "decided_by_name", "decided_at",
                  "decision_note", "created_at"]
        read_only_fields = ["id", "adjustment_number", "status", "created_by", "decided_at",
                            "decision_note", "created_at"]

    def validate_grade(self, grade):
        if not grade.is_active:
            raise serializers.ValidationError("This grade is inactive.")
        return grade

    def create(self, validated_data):
        return services.create_adjustment(user=self.context["request"].user, **validated_data)