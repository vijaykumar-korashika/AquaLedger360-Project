from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Role, User
from .permissions import manageable_roles, user_permissions

LAST_ONE_PROTECTED = {Role.OWNER, Role.SUPER_ADMIN}


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone", "role", "can_approve", "is_active",
                  "must_change_password", "last_login", "created_at"]
        read_only_fields = ["id", "can_approve", "must_change_password", "last_login",
                            "created_at"]

    def validate_email(self, value):
        email = value.strip().lower()
        taken = User.objects.filter(email__iexact=email)
        if self.instance:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return email

    def validate_role(self, value):
        if self.instance and value == self.instance.role:
            return value   # unchanged
        actor = self.context["request"].user
        if value not in manageable_roles(actor):
            raise serializers.ValidationError("You cannot assign this role.")
        return value

    def validate(self, attrs):
        user = self.instance
        if user is None:
            return attrs
        actor = self.context["request"].user
        new_role = attrs.get("role", user.role)
        new_active = attrs.get("is_active", user.is_active)
        leaving = new_role != user.role or not new_active

        if user.pk == actor.pk and leaving:
            raise serializers.ValidationError(
                "You cannot change your own role or deactivate your own account.")
        if leaving and user.is_active and user.role in LAST_ONE_PROTECTED:
            others = User.objects.filter(role=user.role, is_active=True).exclude(pk=user.pk)
            if not others.exists():
                raise serializers.ValidationError(
                    f"This is the last active {user.get_role_display()}. Create another one first.")
        return attrs


class LoginSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["name"] = user.full_name
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = {
            "id": str(self.user.id),
            "full_name": self.user.full_name,
            "role": self.user.role,
            "permissions": sorted(user_permissions(self.user)),
            "must_change_password": self.user.must_change_password,
        }
        return data


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Your current password is incorrect."})
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": "Choose a password different from the current one."})
        try:
            validate_password(attrs["new_password"], user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"new_password": list(error.messages)})
        return attrs