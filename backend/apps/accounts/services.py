import secrets

from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

# No look-alike characters (0/O, 1/l/I) so a password read aloud or from paper is not misread.
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"


def generate_temporary_password(length=12):
    while True:
        candidate = "".join(secrets.choice(_ALPHABET) for _ in range(length))
        if (any(c.isdigit() for c in candidate) and any(c.islower() for c in candidate)
                and any(c.isupper() for c in candidate)):
            return candidate


def revoke_sessions(user):
    """Ends every sign-in the user has: their refresh tokens can no longer be used."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def record_password_event(actor, user, note):
    """Audit entry that a password was issued, reset or changed. The password is never stored."""
    from apps.audit.context import get_ip
    from apps.audit.models import AuditLog

    AuditLog.objects.create(
        actor=actor, actor_email=actor.email, action="update", entity_type="accounts.user",
        entity_id=str(user.pk), entity_label=str(user)[:200],
        changes={"password": ["(hidden)", note]}, ip_address=get_ip())