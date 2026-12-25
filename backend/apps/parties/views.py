from rest_framework import mixins, viewsets
from apps.accounts.permissions import HasRolePermission
from .models import Farmer, Customer
from .serializers import FarmerSerializer, CustomerSerializer
from rest_framework.decorators import action
from rest_framework.response import Response
from .serializers import CreditLimitSerializer

class BaseManagedViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                         mixins.UpdateModelMixin, mixins.ListModelMixin,
                         viewsets.GenericViewSet):
    """No destroy: records are deactivated, never deleted."""
    permission_classes = [HasRolePermission]


class FarmerViewSet(BaseManagedViewSet):
    queryset = Farmer.objects.all()
    serializer_class = FarmerSerializer
    required_permissions = {"list": "farmer.view", "retrieve": "farmer.view", "*": "farmer.manage"}
    filterset_fields = ["is_active", "village"]
    search_fields = ["name", "phone", "code", "village"]
    ordering_fields = ["name", "created_at"]


class CustomerViewSet(BaseManagedViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    required_permissions = {"list": "customer.view", "retrieve": "customer.view", "*": "customer.manage"}
    filterset_fields = ["is_active", "customer_type", "city"]
    search_fields = ["name", "phone", "code", "city"]
    ordering_fields = ["name", "created_at"]


class CustomerViewSet(BaseManagedViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    required_permissions = {
        "list": "customer.view", "retrieve": "customer.view",
        "credit_limit": "customer.credit.manage",
        "*": "customer.manage",
    }
    filterset_fields = ["is_active", "customer_type", "city"]
    search_fields = ["name", "phone", "code", "city"]
    ordering_fields = ["name", "created_at"]

    @action(detail=True, methods=["post"], url_path="credit-limit")
    def credit_limit(self, request, pk=None):
        """The only way to change a credit limit. 0 means a cash customer."""
        data = CreditLimitSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        customer = self.get_object()
        customer.credit_limit = data.validated_data["credit_limit"]
        customer.save(update_fields=["credit_limit", "updated_at"])   # also written to the audit log
        return Response(CustomerSerializer(customer, context={"request": request}).data)