
from django.utils import timezone

from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission, user_permissions

from .models import ShrimpGrade, DailyRate, RateType
from .serializers import ShrimpGradeSerializer, DailyRateSerializer


class DailyRatePagination(PageNumberPagination):
    page_size = 20


class ShrimpGradeViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    queryset = ShrimpGrade.objects.all()
    serializer_class = ShrimpGradeSerializer
    permission_classes = [HasRolePermission]

    required_permissions = {
        "list": "catalog.view",
        "retrieve": "catalog.view",
        "*": "catalog.manage",
    }

    filterset_fields = ["is_active"]


class DailyRateViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = DailyRateSerializer
    permission_classes = [HasRolePermission]
    pagination_class = DailyRatePagination

    _view = ("rate.purchase.view", "rate.sell.view")

    required_permissions = {
        "list": _view,
        "retrieve": _view,
        "current": _view,
        "*": "rate.manage",
    }

    filterset_fields = ["grade", "rate_type", "effective_date"]
    ordering_fields = ["effective_date", "rate_per_kg"]

    def get_queryset(self):
        perms = user_permissions(self.request.user)

        allowed = []

        if "rate.purchase.view" in perms:
            allowed.append(RateType.PURCHASE)

        if "rate.sell.view" in perms:
            allowed.append(RateType.SELL)

        return DailyRate.objects.select_related("grade").filter(
            rate_type__in=allowed
        )

    def perform_create(self, serializer):
        serializer.save(set_by=self.request.user)

    @action(detail=False, methods=["get"])
    def current(self, request):
        """Latest effective rate per grade. Optional ?rate_type=sell|purchase"""

        qs = self.get_queryset().filter(
            effective_date__lte=timezone.localdate()
        )

        rate_type = request.query_params.get("rate_type")

        if rate_type:
            qs = qs.filter(rate_type=rate_type)

        qs = qs.order_by(
            "grade_id",
            "rate_type",
            "-effective_date"
        ).distinct("grade_id", "rate_type")

        return Response(self.get_serializer(qs, many=True).data)
