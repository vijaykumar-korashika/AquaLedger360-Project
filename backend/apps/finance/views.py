from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission
from . import services
from .models import Payment
from .serializers import PaymentSerializer, ReasonSerializer


class PaymentViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                     mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = PaymentSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {
        "list": "finance.view", "retrieve": "finance.view", "create": "finance.create",
        "approve": "finance.approve", "reject": "finance.approve", "reverse": "finance.approve",
    }
    filterset_fields = ["direction", "status", "customer", "farmer", "mode", "payment_date"]
    search_fields = ["payment_number", "reference_no", "customer__name", "farmer__name"]
    ordering_fields = ["payment_date", "amount", "created_at"]

    def get_queryset(self):
        return (Payment.objects
                .select_related("customer", "farmer", "recorded_by")
                .prefetch_related("allocations__sales_order", "allocations__purchase_order")
                .order_by("-created_at"))

    def _respond(self, payment):
        return Response(self.get_serializer(self.get_queryset().get(pk=payment.pk)).data)

    def _reason(self, request):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data["reason"]

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._respond(services.approve_payment(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.reject_payment(self.get_object(), request.user, reason))

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.reverse_payment(self.get_object(), request.user, reason))


class DuesViewSet(viewsets.ViewSet):
    permission_classes = [HasRolePermission]
    required_permissions = {"customers": "finance.view", "farmers": "finance.view"}

    @action(detail=False, methods=["get"])
    def customers(self, request):
        """What each customer owes (confirmed orders onward, minus payments)."""
        return Response(services.customer_dues())

    @action(detail=False, methods=["get"])
    def farmers(self, request):
        """What each farmer is owed (accepted goods received, minus payments)."""
        return Response(services.farmer_dues())