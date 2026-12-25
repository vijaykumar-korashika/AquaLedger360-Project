from decimal import Decimal

from rest_framework import serializers

from apps.core.serializers import ReasonSerializer  # noqa: F401
from . import services
from .models import SalesItem, SalesOrder, SalesStatusLog


class SalesItemSerializer(serializers.ModelSerializer):
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    quantity_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0.01"))
    rate_per_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0.01"), required=False)

    class Meta:
        model = SalesItem
        fields = ["id", "grade", "grade_count", "warehouse", "warehouse_name",
                  "quantity_kg", "list_rate", "rate_per_kg", "amount"]
        read_only_fields = ["id", "list_rate", "amount"]

    def validate_grade(self, grade):
        if not grade.is_active:
            raise serializers.ValidationError("This grade is inactive.")
        return grade

    def validate_warehouse(self, warehouse):
        if not warehouse.is_active:
            raise serializers.ValidationError("This warehouse is inactive.")
        return warehouse


class SalesStatusLogSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source="changed_by.full_name", read_only=True)

    class Meta:
        model = SalesStatusLog
        fields = ["from_status", "to_status", "changed_by_name", "remark", "created_at"]


class SalesOrderSerializer(serializers.ModelSerializer):
    items = SalesItemSerializer(many=True)
    history = SalesStatusLogSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = SalesOrder
        fields = ["id", "order_number", "customer", "customer_name", "order_date", "status",
                  "notes", "total_amount", "amount_paid", "approval_reason", "auto_approved",
                  "status_reason", "created_by", "created_by_name", "approved_by",
                  "approved_at", "items", "history", "created_at"]
        read_only_fields = ["id", "order_number", "order_date", "status", "total_amount",
                            "amount_paid", "approval_reason", "auto_approved", "status_reason",
                            "created_by", "approved_by", "approved_at", "created_at"]

    def validate_customer(self, customer):
        if not customer.is_active:
            raise serializers.ValidationError("This customer is inactive.")
        return customer

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("At least one item is required.")
        keys = [(i["grade"].id, i["warehouse"].id) for i in items]
        if len(keys) != len(set(keys)):
            raise serializers.ValidationError(
                "Each grade and warehouse combination can appear only once per order.")
        return items

    def create(self, validated_data):
        return services.create_sales_order(user=self.context["request"].user, **validated_data)

    def update(self, instance, validated_data):
        return services.update_sales_order(instance, user=self.context["request"].user,
                                           **validated_data)