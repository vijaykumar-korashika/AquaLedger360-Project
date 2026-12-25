from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasRolePermission
from . import services


class DateRangeSerializer(serializers.Serializer):
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)


def get_range(request, max_days):
    """Reads ?from=YYYY-MM-DD&to=YYYY-MM-DD. Defaults to the current month so far."""
    raw = {key: request.query_params[param]
           for key, param in (("start", "from"), ("end", "to")) if param in request.query_params}
    parsed = DateRangeSerializer(data=raw)
    parsed.is_valid(raise_exception=True)
    end = parsed.validated_data.get("end", timezone.localdate())
    start = parsed.validated_data.get("start", end.replace(day=1))
    if start > end:
        raise serializers.ValidationError("'from' must not be after 'to'.")
    if (end - start).days + 1 > max_days:
        raise serializers.ValidationError(f"The date range cannot exceed {max_days} days.")
    return start, end


class ReportViewSet(viewsets.ViewSet):
    permission_classes = [HasRolePermission]
    required_permissions = {"summary": "report.view", "trend": "report.view"}

    @action(detail=False, methods=["get"])
    def summary(self, request):
        start, end = get_range(request, 366)
        return Response(services.summary(start, end))

    @action(detail=False, methods=["get"])
    def trend(self, request):
        start, end = get_range(request, 93)
        return Response(services.trend(start, end))