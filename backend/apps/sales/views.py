from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission
from . import services
from .models import SalesOrder
from .serializers import ReasonSerializer, SalesOrderSerializer


class SalesOrderViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                        mixins.UpdateModelMixin, mixins.ListModelMixin,
                        viewsets.GenericViewSet):
    serializer_class = SalesOrderSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {
        "list": "sales.view", "retrieve": "sales.view",
        "create": "sales.create", "update": "sales.create",
        "partial_update": "sales.create", "submit": "sales.create", "cancel": "sales.create",
        "approve": "sales.approve", "reject": "sales.approve",
    }
    filterset_fields = ["status", "customer", "order_date"]
    search_fields = ["order_number", "customer__name", "customer__code"]
    ordering_fields = ["order_date", "total_amount", "created_at"]

    def get_queryset(self):
        return (SalesOrder.objects
                .select_related("customer", "created_by", "approved_by")
                .prefetch_related("items__grade", "items__warehouse", "history__changed_by")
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