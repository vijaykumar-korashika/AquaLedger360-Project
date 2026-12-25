from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission
from . import services
from .models import Expense, ExpenseCategory
from .serializers import ExpenseCategorySerializer, ExpenseSerializer, ReasonSerializer


class ExpenseCategoryViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                             mixins.UpdateModelMixin, mixins.ListModelMixin,
                             viewsets.GenericViewSet):
    queryset = ExpenseCategory.objects.all()
    serializer_class = ExpenseCategorySerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "expense.view", "retrieve": "expense.view",
                            "*": "expense.manage"}
    filterset_fields = ["is_active"]


class ExpenseViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                     mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = ExpenseSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {
        "list": "expense.view", "retrieve": "expense.view",
        "create": "expense.create", "cancel": "expense.create",
        "approve": "expense.approve", "reject": "expense.approve",
    }
    filterset_fields = ["status", "category", "expense_date", "mode"]
    search_fields = ["expense_number", "description", "reference_no"]
    ordering_fields = ["expense_date", "amount", "created_at"]

    def get_queryset(self):
        return (Expense.objects.select_related("category", "created_by")
                .order_by("-created_at"))

    def _respond(self, expense):
        return Response(self.get_serializer(self.get_queryset().get(pk=expense.pk)).data)

    def _reason(self, request):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data["reason"]

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._respond(services.approve_expense(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.reject_expense(self.get_object(), request.user, reason))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reason = self._reason(request)
        return self._respond(services.cancel_expense(self.get_object(), request.user, reason))