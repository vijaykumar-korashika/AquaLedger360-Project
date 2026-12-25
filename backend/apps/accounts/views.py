from django.db.models import Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.core.Execpetions import BusinessRuleError
from .models import Role, User
from .permissions import HasRolePermission, manageable_roles, user_permissions
from .serializers import ChangePasswordSerializer, LoginSerializer, UserSerializer
from .services import generate_temporary_password, record_password_event, revoke_sessions


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    permission_classes = []
    authentication_classes = []


class UserViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                  mixins.ListModelMixin, viewsets.GenericViewSet):
    """No delete: accounts are deactivated, never removed."""
    serializer_class = UserSerializer
    permission_classes = [HasRolePermission]
    required_permissions = {"list": "user.view", "retrieve": "user.view", "*": "user.manage"}
    filterset_fields = ["role", "is_active"]
    search_fields = ["email", "full_name", "phone"]
    ordering_fields = ["full_name", "created_at", "last_login"]

    def get_queryset(self):
        queryset = User.objects.all()
        actor = self.request.user
        if actor.role != Role.SUPER_ADMIN:
            # An Owner sees the staff they manage, and themselves.
            queryset = queryset.filter(Q(role__in=manageable_roles(actor)) | Q(pk=actor.pk))
        return queryset.order_by("full_name")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        password = generate_temporary_password()
        user = User.objects.create_user(
            password=password, must_change_password=True, **serializer.validated_data)
        record_password_event(request.user, user, "temporary password issued at creation")
        return Response({**UserSerializer(user).data, "temporary_password": password},
                        status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        before = (serializer.instance.role, serializer.instance.is_active)
        user = serializer.save()
        if (user.role, user.is_active) != before:
            revoke_sessions(user)   # a role or status change ends their sign-ins

    @action(detail=False, methods=["get"])
    def roles(self, request):
        """The roles the signed-in administrator is allowed to assign."""
        allowed = sorted(manageable_roles(request.user), key=lambda r: Role(r).label)
        return Response([{"value": role, "label": Role(role).label} for role in allowed])

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        user = self.get_object()
        if user.pk == request.user.pk:
            raise BusinessRuleError("Use Change password to change your own password.")
        password = generate_temporary_password()
        user.set_password(password)
        user.must_change_password = True
        user.save(update_fields=["password", "must_change_password", "updated_at"])
        revoke_sessions(user)
        record_password_event(request.user, user, "reset by administrator")
        return Response({"temporary_password": password})


@api_view(["GET"])
def me(request):
    data = UserSerializer(request.user).data
    data["permissions"] = sorted(user_permissions(request.user))
    return Response(data)


@api_view(["POST"])
def change_password(request):
    serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    user = request.user
    user.set_password(serializer.validated_data["new_password"])
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password", "updated_at"])
    revoke_sessions(user)                       # every old sign-in ends...
    record_password_event(user, user, "changed by the user")
    refresh = RefreshToken.for_user(user)       # ...and this device gets fresh tokens
    return Response({"access": str(refresh.access_token), "refresh": str(refresh)})


@api_view(["POST"])
def logout(request):
    try:
        RefreshToken(request.data["refresh"]).blacklist()
    except Exception:
        return Response({"detail": "Invalid token"}, status=status.HTTP_400_BAD_REQUEST)
    return Response(status=status.HTTP_205_RESET_CONTENT)