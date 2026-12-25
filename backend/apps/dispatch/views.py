from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission
from . import services
from .models import Dispatch, Vehicle
from .serializers import (DeliverSerializer, DispatchSerializer, ReasonSerializer,
                          ShipSerializer, VehicleSerializer)


class VehicleViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                     mixins.UpdateModelMixin, mixins.ListModelMixin,
                     viewsets.GenericViewSet):
    queryset = Vehicle.objects.all()
    serializer_class = VehicleSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "delivery.view", "retrieve": "delivery.view",
                            "*": "delivery.manage"}
    filterset_fields = ["is_active", "vehicle_type"]
    search_fields = ["registration_number"]


class DispatchViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                      mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = DispatchSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {
        "list": "delivery.view", "retrieve": "delivery.view",
        "create": "inventory.manage", "cancel": "inventory.manage",
        "ship": "delivery.manage", "deliver": "delivery.manage",
    }
    filterset_fields = ["status", "order", "vehicle"]
    search_fields = ["dispatch_number", "order__order_number", "order__customer__name"]
    ordering_fields = ["created_at", "dispatched_at", "delivered_at"]

    def get_queryset(self):
        return (Dispatch.objects
                .select_related("order", "order__customer", "vehicle", "packed_by")
                .prefetch_related("order__items__grade", "order__items__warehouse")
                .order_by("-created_at"))

    def _respond(self, dispatch):
        fresh = self.get_queryset().get(pk=dispatch.pk)
        return Response(self.get_serializer(fresh).data)

    # Named "ship" (not "dispatch"): View.dispatch() is Django's request handler.
    @action(detail=True, methods=["post"], url_path="dispatch")
    def ship(self, request, pk=None):
        data = ShipSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        dispatch = services.ship_dispatch(self.get_object(), request.user, **data.validated_data)
        return self._respond(dispatch)

    @action(detail=True, methods=["post"])
    def deliver(self, request, pk=None):
        data = DeliverSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        dispatch = services.deliver_dispatch(self.get_object(), request.user, **data.validated_data)
        return self._respond(dispatch)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        data = ReasonSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        dispatch = services.cancel_packing(self.get_object(), request.user,
                                           data.validated_data["reason"])
        return self._respond(dispatch)