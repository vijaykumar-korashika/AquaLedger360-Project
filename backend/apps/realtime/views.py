# apps/realtime/views.py
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .tickets import TTL_SECONDS, issue_ticket


@api_view(["POST"])
def ticket(request):
    """Trade a valid login for a one-time WebSocket ticket (valid 30 seconds)."""
    return Response({"ticket": issue_ticket(request.user), "expires_in": TTL_SECONDS})