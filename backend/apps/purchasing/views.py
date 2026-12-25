from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission
from . import services
from .models import PurchaseOrder
from .serializers import PurchaseOrderSerializer, ReasonSerializer


class PurchaseOrderViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                           mixins.UpdateModelMixin, mixins.ListModelMixin,
                           viewsets.GenericViewSet):
    serializer_class = PurchaseOrderSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {
        "list": "purchase.view", "retrieve": "purchase.view",
        "create": "purchase.create", "update": "purchase.create",
        "partial_update": "purchase.create", "submit": "purchase.create",
        "cancel": "purchase.create",
        "approve": "purchase.approve", "reject": "purchase.approve",
    }
    filterset_fields = ["status", "farmer", "purchase_date"]
    search_fields = ["po_number", "farmer__name", "farmer__code"]
    ordering_fields = ["purchase_date", "total_amount", "created_at"]

    def get_queryset(self):
        return (PurchaseOrder.objects
                .select_related("farmer", "created_by", "approved_by")
                .prefetch_related("items__grade", "history__changed_by")
                .order_by("-created_at"))

    def _respond(self, order):
        fresh = self.get_queryset().get(pk=order.pk)
        return Response(self.get_serializer(fresh).data)

    def _reason(self, request):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data["reason"]

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._respond(services.submit_order(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._respond(services.approve_order(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.reject_order(self.get_object(), request.user, reason))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.cancel_order(self.get_object(), request.user, reason))