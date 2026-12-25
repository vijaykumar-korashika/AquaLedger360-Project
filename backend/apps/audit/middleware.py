from .context import _actor, _ip


class AuditContextMiddleware:
    """Clears the actor on every request so one request can never inherit another's user."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        actor_token = _actor.set(None)
        ip_token = _ip.set(request.META.get("REMOTE_ADDR"))
        try:
            return self.get_response(request)
        finally:
            _actor.reset(actor_token)
            _ip.reset(ip_token)