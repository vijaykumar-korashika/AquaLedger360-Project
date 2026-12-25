from django.db.models import Sum
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission
from apps.core.serializers import ReasonSerializer
from . import services
from .models import GoodsReceipt, StockBalance, StockLedger, Warehouse
from .serializers import (GoodsReceiptSerializer, StockBalanceSerializer,
                          StockLedgerSerializer, WarehouseSerializer)

from .models import StockAdjustment, StockTransfer
from .serializers import StockAdjustmentSerializer, StockTransferSerializer



class WarehouseViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                       mixins.UpdateModelMixin, mixins.ListModelMixin,
                       viewsets.GenericViewSet):
    queryset = Warehouse.objects.all()
    serializer_class = WarehouseSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "inventory.view", "retrieve": "inventory.view",
                            "*": "warehouse.manage"}
    filterset_fields = ["is_active", "warehouse_type"]
    search_fields = ["name", "code"]


class StockBalanceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                          viewsets.GenericViewSet):
    queryset = (StockBalance.objects.select_related("warehouse", "grade")
                .order_by("warehouse__name", "grade__count_per_kg"))
    serializer_class = StockBalanceSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "inventory.view", "retrieve": "inventory.view",
                            "summary": "inventory.view"}
    filterset_fields = ["warehouse", "grade"]

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """Total stock per grade across warehouses (honours ?warehouse=)."""
        rows = (self.filter_queryset(self.get_queryset()).order_by()
                .values("grade__count_per_kg").annotate(total_kg=Sum("quantity_kg"))
                .order_by("grade__count_per_kg"))
        return Response([{"grade_count": r["grade__count_per_kg"], "total_kg": r["total_kg"]}
                         for r in rows])


class StockLedgerViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                         viewsets.GenericViewSet):
    queryset = StockLedger.objects.select_related("warehouse", "grade", "created_by")
    serializer_class = StockLedgerSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "ledger.view", "retrieve": "ledger.view"}
    filterset_fields = ["warehouse", "grade", "movement_type", "reference_type", "reference_id"]
    ordering_fields = ["created_at"]


class GoodsReceiptViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                          mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = GoodsReceiptSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "receipt.view", "retrieve": "receipt.view",
                            "create": "inventory.manage", "cancel": "inventory.manage"}
    filterset_fields = ["status", "warehouse", "purchase_order", "received_date"]
    search_fields = ["grn_number", "purchase_order__po_number", "batch_no"]
    ordering_fields = ["received_date", "created_at"]

    def get_queryset(self):
        return (GoodsReceipt.objects
                .select_related("purchase_order", "warehouse", "received_by")
                .prefetch_related("items__grade").order_by("-created_at"))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        receipt = services.cancel_goods_receipt(
            self.get_object(), request.user, serializer.validated_data["reason"])
        fresh = self.get_queryset().get(pk=receipt.pk)
        return Response(self.get_serializer(fresh).data)



class StockTransferViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                           mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = StockTransferSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "ledger.view", "retrieve": "ledger.view",
                            "create": "inventory.manage"}
    filterset_fields = ["from_warehouse", "to_warehouse", "transfer_date"]
    search_fields = ["transfer_number"]
    ordering_fields = ["transfer_date", "created_at"]

    def get_queryset(self):
        return (StockTransfer.objects
                .select_related("from_warehouse", "to_warehouse", "created_by")
                .prefetch_related("items__grade").order_by("-created_at"))


class StockAdjustmentViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                             mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = StockAdjustmentSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {
        "list": "ledger.view", "retrieve": "ledger.view",
        "create": "inventory.manage", "cancel": "inventory.manage",
        "approve": "inventory.approve", "reject": "inventory.approve",
    }
    filterset_fields = ["status", "warehouse", "grade", "reason", "direction"]
    search_fields = ["adjustment_number", "remark"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        return (StockAdjustment.objects
                .select_related("warehouse", "grade", "created_by", "decided_by")
                .order_by("-created_at"))

    def _respond(self, adjustment):
        fresh = self.get_queryset().get(pk=adjustment.pk)
        return Response(self.get_serializer(fresh).data)

    def _reason(self, request):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data["reason"]

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._respond(services.approve_adjustment(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.reject_adjustment(self.get_object(), request.user, reason))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.cancel_adjustment(self.get_object(), request.user, reason))