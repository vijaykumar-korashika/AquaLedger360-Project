from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from . import services
from .models import PurchaseItem, PurchaseOrder, PurchaseStatusLog
from apps.core.serializers import ReasonSerializer  # noqa: F401


class PurchaseItemSerializer(serializers.ModelSerializer):
    grade_count = serializers.IntegerField(source="grade.count_per_kg", read_only=True)
    quantity_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0.01"))
    rate_per_kg = serializers.DecimalField(max_digits=10, decimal_places=2,
                                           min_value=Decimal("0.01"), required=False)

    class Meta:
        model = PurchaseItem
        fields = ["id", "grade", "grade_count", "quantity_kg", "rate_per_kg", "amount"]
        read_only_fields = ["id", "amount"]

    def validate_grade(self, grade):
        if not grade.is_active:
            raise serializers.ValidationError("This grade is inactive.")
        return grade


class StatusLogSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source="changed_by.full_name", read_only=True)

    class Meta:
        model = PurchaseStatusLog
        fields = ["from_status", "to_status", "changed_by_name", "remark", "created_at"]


class PurchaseOrderSerializer(serializers.ModelSerializer):
    items = PurchaseItemSerializer(many=True)
    history = StatusLogSerializer(many=True, read_only=True)
    farmer_name = serializers.CharField(source="farmer.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = PurchaseOrder
        fields = ["id", "po_number", "farmer", "farmer_name", "purchase_date", "status",
                  "notes", "total_amount", "auto_approved", "status_reason",
                  "created_by", "created_by_name", "approved_by", "approved_at",
                  "items", "history", "created_at"]
        read_only_fields = ["id", "po_number", "status", "total_amount", "auto_approved",
                            "status_reason", "created_by", "approved_by", "approved_at",
                            "created_at"]

    def validate_farmer(self, farmer):
        if not farmer.is_active:
            raise serializers.ValidationError("This farmer is inactive.")
        return farmer

    def validate_purchase_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Purchase date cannot be in the future.")
        return value

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("At least one item is required.")
        grades = [i["grade"].id for i in items]
        if len(grades) != len(set(grades)):
            raise serializers.ValidationError("Each grade can appear only once per order.")
        return items

    def create(self, validated_data):
        return services.create_purchase_order(user=self.context["request"].user, **validated_data)

    def update(self, instance, validated_data):
        return services.update_purchase_order(instance, user=self.context["request"].user,
                                              **validated_data)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)