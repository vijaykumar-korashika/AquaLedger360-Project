import secrets

from django.core.cache import cache

TTL_SECONDS = 30


def issue_ticket(user):
    ticket = secrets.token_urlsafe(32)
    cache.set(f"ws-ticket:{ticket}", str(user.id), timeout=TTL_SECONDS)
    return ticket


def redeem_ticket(ticket):
    """Returns the user id once; the ticket is destroyed on first use."""
    if not ticket:
        return None
    key = f"ws-ticket:{ticket}"
    user_id = cache.get(key)
    if user_id is None or not cache.delete(key):
        return None
    return user_id