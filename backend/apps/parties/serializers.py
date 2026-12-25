from rest_framework import serializers
from apps.accounts.permissions import user_permissions
from .models import Farmer, Customer
from decimal import Decimal


class CreditLimitSerializer(serializers.Serializer):
    credit_limit = serializers.DecimalField(max_digits=12, decimal_places=2,min_value=Decimal("0"))

class FarmerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Farmer
        fields = ["id", "code", "name", "phone", "village", "address", "is_active", "created_at"]
        read_only_fields = ["id", "code", "created_at"]


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "code", "name", "phone", "customer_type", "address", "city",
                  "gst_number", "credit_limit", "is_active", "created_at"]
        read_only_fields = ["id", "code", "created_at"]

    def validate_credit_limit(self, value):
        user = self.context["request"].user
        current = self.instance.credit_limit if self.instance else 0
        if value != current and "customer.credit.manage" not in user_permissions(user):
            raise serializers.ValidationError("You are not allowed to change the credit limit.")
        return value