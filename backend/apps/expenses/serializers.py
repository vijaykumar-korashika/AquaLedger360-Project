from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from apps.core.serializers import ReasonSerializer  # noqa: F401
from apps.finance.models import PaymentMode
from . import services
from .models import Expense, ExpenseCategory


class ExpenseCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ["id", "name", "is_active"]
        read_only_fields = ["id"]


class ExpenseSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    description = serializers.CharField(min_length=3, max_length=300)
    category_name = serializers.CharField(source="category.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = Expense
        fields = ["id", "expense_number", "category", "category_name", "amount", "expense_date",
                  "description", "mode", "reference_no", "status", "auto_approved",
                  "status_reason", "created_by", "created_by_name", "approved_by",
                  "approved_at", "created_at"]
        read_only_fields = ["id", "expense_number", "status", "auto_approved", "status_reason",
                            "created_by", "approved_by", "approved_at", "created_at"]

    def validate_expense_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Expense date cannot be in the future.")
        return value

    def validate(self, attrs):
        if attrs["mode"] != PaymentMode.CASH and not attrs.get("reference_no", "").strip():
            raise serializers.ValidationError(
                {"reference_no": "A reference number is required for this payment mode."})
        return attrs

    def create(self, validated_data):
        return services.create_expense(user=self.context["request"].user, **validated_data)