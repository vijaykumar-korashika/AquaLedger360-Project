# apps/audit/serializers.py
from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "actor", "actor_email", "action", "entity_type", "entity_id",
                  "entity_label", "changes", "ip_address", "created_at"]
        read_only_fields = fields