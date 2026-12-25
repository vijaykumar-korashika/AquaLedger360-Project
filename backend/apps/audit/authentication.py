from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

from .context import set_actor

# While a temporary password is still in place, only these calls are allowed.
ALLOWED_WHILE_PASSWORD_CHANGE_PENDING = {
    "/api/v1/auth/me/",
    "/api/v1/auth/change-password/",
    "/api/v1/auth/logout/",
}


class AuditedJWTAuthentication(JWTAuthentication):
    """JWT login, plus: names the acting user for the audit log, and blocks the API
    until a temporary password has been replaced."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user = result[0]
        if user.must_change_password and request.path not in ALLOWED_WHILE_PASSWORD_CHANGE_PENDING:
            raise PermissionDenied("You must set a new password before continuing.",
                                   code="password_change_required")
        set_actor(user)
        return result