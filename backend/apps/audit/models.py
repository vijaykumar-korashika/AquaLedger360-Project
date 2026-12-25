from django.conf import settings
from django.db import models

from apps.core.models import BaseModel


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, *args, **kwargs):
        raise NotImplementedError("Audit log rows are append-only.")

    def delete(self):
        raise NotImplementedError("Audit log rows are append-only.")


class AuditLog(BaseModel):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              null=True, blank=True, related_name="+")
    actor_email = models.CharField(max_length=254, blank=True)  # kept even if the user changes
    action = models.CharField(max_length=10)                    # create / update
    entity_type = models.CharField(max_length=60)               # e.g. "sales.salesorder"
    entity_id = models.CharField(max_length=40)
    entity_label = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict)                    # {field: [old, new]}
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["entity_type", "entity_id"]),
            models.Index(fields=["actor", "created_at"]),
            models.Index(fields=["created_at"]),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise NotImplementedError("Audit log rows are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise NotImplementedError("Audit log rows are append-only.")