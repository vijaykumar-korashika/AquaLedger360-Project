# apps/audit/views.py
import django_filters as filters
from rest_framework import mixins, viewsets

from apps.accounts.models import Role
from apps.accounts.permissions import HasRolePermission
from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogFilter(filters.FilterSet):
    date_from = filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    date_to = filters.DateFilter(field_name="created_at", lookup_expr="date__lte")

    class Meta:
        model = AuditLog
        fields = ["actor", "action", "entity_type", "entity_id"]


class AuditLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                      viewsets.GenericViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "audit.view", "retrieve": "audit.view"}
    filterset_class = AuditLogFilter
    search_fields = ["entity_label", "actor_email"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        queryset = AuditLog.objects.select_related("actor")
        if self.request.user.role == Role.SUPER_ADMIN:
            # IT sees who changed users and roles, never business amounts.
            queryset = queryset.filter(entity_type="accounts.user")
        return queryset.order_by("-created_at")