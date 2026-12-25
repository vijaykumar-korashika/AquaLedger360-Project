from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.accounts.models import User
from .tickets import redeem_ticket


class EventsConsumer(AsyncJsonWebsocketConsumer):
    """One socket per signed-in browser tab. Server to client only (plus ping)."""

    @database_sync_to_async
    def _user_from_ticket(self, ticket):
        user_id = redeem_ticket(ticket)
        if user_id is None:
            return None
        return User.objects.filter(pk=user_id, is_active=True).first()

    async def connect(self):
        query = parse_qs(self.scope["query_string"].decode())
        user = await self._user_from_ticket(query.get("ticket", [None])[0])
        if user is None:
            await self.close(code=4401)
            return
        self.user_groups = [f"user.{user.id}", f"role.{user.role}"]
        for group in self.user_groups:
            await self.channel_layer.group_add(group, self.channel_name)
        await self.accept()
        await self.send_json({"event": "connected",
                              "data": {"user": str(user.id), "role": user.role}})

    async def disconnect(self, code):
        for group in getattr(self, "user_groups", []):
            await self.channel_layer.group_discard(group, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if content.get("type") == "ping":
            await self.send_json({"event": "pong"})

    async def broadcast(self, message):
        await self.send_json({"event": message["event"], "data": message["data"]})