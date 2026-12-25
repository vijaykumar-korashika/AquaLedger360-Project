from apps.accounts.models import User
from apps.realtime.publisher import publish
from .models import Notification


def notify(users, *, category, title, message, entity_type="", entity_id=""):
    """Save a notification per user (in the caller's transaction) and push it live."""
    created = [Notification.objects.create(
        recipient=user, category=category, title=title, message=message,
        entity_type=entity_type, entity_id=entity_id) for user in users]
    for item in created:
        publish("notification.new",
                {"id": str(item.id), "category": item.category, "title": item.title},
                user_ids=[item.recipient_id])
    return created


def notify_roles(roles, **kwargs):
    users = User.objects.filter(role__in=list(roles), is_active=True)
    return notify(users, **kwargs)