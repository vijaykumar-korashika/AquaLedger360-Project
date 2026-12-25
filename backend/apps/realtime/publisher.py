import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

logger = logging.getLogger(__name__)


def publish(event_type, data, *, roles=(), user_ids=()):
    """Send an event to role and user groups, but only after the database commit."""
    groups = ([f"role.{getattr(r, 'value', r)}" for r in roles]
              + [f"user.{u}" for u in user_ids])

    def send():
        try:
            layer = get_channel_layer()
            if layer is None:
                return
            message = {"type": "broadcast", "event": event_type, "data": data}
            for group in groups:
                async_to_sync(layer.group_send)(group, message)
        except Exception:   # live updates are best-effort and must never break business work
            logger.exception("Could not publish %s", event_type)

    if groups:
        transaction.on_commit(send)