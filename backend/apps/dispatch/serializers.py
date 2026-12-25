import re

from rest_framework import serializers

from apps.core.serializers import ReasonSerializer  # noqa: F401
from apps.parties.models import phone_validator
from apps.sales.models import SalesOrder
from . import services
from .models import Dispatch, Vehicle


class VehicleSerializer(serializers.ModelSerializer):
    # Declared explicitly so the value is normalised before uniqueness is checked.
    registration_number = serializers.CharField(max_length=20)

    class Meta:
        model = Vehicle
        fields = ["id", "registration_number", "vehicle_type", "capacity_kg",
                  "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_registration_number(self, value):
        number = re.sub(r"[\s-]", "", value).upper()
        if not re.fullmatch(r"[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4}", number):
            raise serializers.ValidationError("Enter a valid registration number, e.g. TS09AB1234.")
        taken = Vehicle.objects.filter(registration_number=number)
        if self.instance:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError("A vehicle with this number already exists.")
        return number


class DispatchSerializer(serializers.ModelSerializer):
    """Price-free by design: delivery staff see items and quantities only."""
    order = serializers.PrimaryKeyRelatedField(queryset=SalesOrder.objects.all())
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    customer_name = serializers.CharField(source="order.customer.name", read_only=True)
    customer_phone = serializers.CharField(source="order.customer.phone", read_only=True)
    vehicle_number = serializers.CharField(source="vehicle.registration_number",
                                           read_only=True, default=None)
    packed_by_name = serializers.CharField(source="packed_by.full_name", read_only=True)
    box_count = serializers.IntegerField(min_value=1)
    delivery_address = serializers.CharField(required=False, allow_blank=True)
    items = serializers.SerializerMethodField()
    total_kg = serializers.SerializerMethodField()

    class Meta:
        model = Dispatch
        fields = ["id", "dispatch_number", "order", "order_number", "customer_name",
                  "customer_phone", "status", "box_count", "delivery_address", "packing_notes",
                  "packed_by_name", "packed_at", "vehicle", "vehicle_number", "driver_name",
                  "driver_phone", "dispatched_at", "delivered_at", "received_by_name",
                  "delivery_notes", "cancel_reason", "items", "total_kg", "created_at"]
        read_only_fields = ["id", "dispatch_number", "status", "packed_at", "vehicle",
                            "driver_name", "driver_phone", "dispatched_at", "delivered_at",
                            "received_by_name", "delivery_notes", "cancel_reason", "created_at"]

    def get_items(self, obj):
        return [{"grade_count": i.grade.count_per_kg, "warehouse": i.warehouse.name,
                 "quantity_kg": i.quantity_kg} for i in obj.order.items.all()]

    def get_total_kg(self, obj):
        return sum(i.quantity_kg for i in obj.order.items.all())

    def create(self, validated_data):
        return services.pack_order(user=self.context["request"].user, **validated_data)


class ShipSerializer(serializers.Serializer):
    vehicle = serializers.PrimaryKeyRelatedField(queryset=Vehicle.objects.all())
    driver_name = serializers.CharField(max_length=100)
    driver_phone = serializers.CharField(validators=[phone_validator])


class DeliverSerializer(serializers.Serializer):
    received_by_name = serializers.CharField(max_length=100)
    delivery_notes = serializers.CharField(required=False, allow_blank=True, default="")