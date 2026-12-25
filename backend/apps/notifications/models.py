from django.conf import settings
from django.db import models

from apps.core.models import BaseModel


class NotificationCategory(models.TextChoices):
    APPROVAL = "approval", "Approval needed"
    LOW_STOCK = "low_stock", "Low stock"
    CREDIT = "credit", "Credit limit"
    SUMMARY = "summary", "Daily summary"
    SYSTEM = "system", "System"


class Notification(BaseModel):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name="notifications")
    category = models.CharField(max_length=20, choices=NotificationCategory.choices)
    title = models.CharField(max_length=150)
    message = models.TextField()
    entity_type = models.CharField(max_length=60, blank=True)   # e.g. "sales.salesorder"
    entity_id = models.CharField(max_length=40, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "is_read", "created_at"]),
                   models.Index(fields=["category", "entity_id", "created_at"])]

    def __str__(self):
        return f"{self.title} -> {self.recipient_id}"