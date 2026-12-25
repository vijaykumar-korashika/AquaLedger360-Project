from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from apps.core.serializers import ReasonSerializer  # noqa: F401
from . import services
from .models import Payment, PaymentMode


class AllocationInputSerializer(serializers.Serializer):
    order = serializers.UUIDField()   # a sales order for receipts, a purchase order for payments
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))


class PaymentSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    allocations = AllocationInputSerializer(many=True, write_only=True)
    applied_to = serializers.SerializerMethodField()
    customer_name = serializers.CharField(source="customer.name", read_only=True, default=None)
    farmer_name = serializers.CharField(source="farmer.name", read_only=True, default=None)
    recorded_by_name = serializers.CharField(source="recorded_by.full_name", read_only=True)

    class Meta:
        model = Payment
        fields = ["id", "payment_number", "direction", "customer", "customer_name", "farmer",
                  "farmer_name", "amount", "mode", "reference_no", "payment_date", "notes",
                  "status", "status_reason", "recorded_by_name", "approved_by", "approved_at",
                  "reversed_by", "reversed_at", "allocations", "applied_to", "created_at"]
        read_only_fields = ["id", "payment_number", "direction", "status", "status_reason",
                            "approved_by", "approved_at", "reversed_by", "reversed_at",
                            "created_at"]

    def get_applied_to(self, obj):
        return [{"order": a.sales_order_id or a.purchase_order_id,
                 "order_number": (a.sales_order.order_number if a.sales_order_id
                                  else a.purchase_order.po_number),
                 "amount": a.amount} for a in obj.allocations.all()]

    def validate_payment_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Payment date cannot be in the future.")
        return value

    def validate(self, attrs):
        if bool(attrs.get("customer")) == bool(attrs.get("farmer")):
            raise serializers.ValidationError("Provide exactly one of customer or farmer.")
        if attrs["mode"] != PaymentMode.CASH and not attrs.get("reference_no", "").strip():
            raise serializers.ValidationError(
                {"reference_no": "A reference number is required for this payment mode."})
        allocations = attrs["allocations"]
        if not allocations:
            raise serializers.ValidationError({"allocations": "At least one order is required."})
        ids = [a["order"] for a in allocations]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({"allocations": "An order can appear only once."})
        if sum(a["amount"] for a in allocations) != attrs["amount"]:
            raise serializers.ValidationError(
                {"allocations": "Allocations must add up to the payment amount."})
        return attrs

    def create(self, validated_data):
        return services.record_payment(user=self.context["request"].user, **validated_data)