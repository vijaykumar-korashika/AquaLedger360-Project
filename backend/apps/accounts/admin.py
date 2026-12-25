from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import ReadOnlyPasswordHashField

from .models import User


# --------------------------------------------------
# 1. Custom User Creation Form
# --------------------------------------------------

class UserCreationAdminForm(forms.ModelForm):

    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
        required=True,
    )

    password2 = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput,
        required=True,
    )

    class Meta:
        model = User
        fields = (
            "email",
            "full_name",
            "phone",
            "role",
            "can_approve",
            "is_active",
            "is_staff",
        )

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Passwords do not match.")

        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

        return user


# --------------------------------------------------
# 2. Custom User Change Form
# --------------------------------------------------

class UserChangeAdminForm(forms.ModelForm):

    password = ReadOnlyPasswordHashField()

    class Meta:
        model = User
        fields = "__all__"

    def clean_password(self):
        return self.initial.get("password")


# --------------------------------------------------
# 3. Custom Django User Admin
# --------------------------------------------------

@admin.register(User)
class UserAdmin(DjangoUserAdmin):

    form = UserChangeAdminForm
    add_form = UserCreationAdminForm

    list_display = (
        "email",
        "full_name",
        "phone",
        "role",
        "can_approve",
        "is_active",
        "is_staff",
    )

    list_filter = (
        "role",
        "can_approve",
        "is_active",
        "is_staff",
    )

    search_fields = (
        "email",
        "full_name",
        "phone",
    )

    ordering = ("email",)

    filter_horizontal = (
        "groups",
        "user_permissions",
    )

    readonly_fields = (
        "id",
        "last_login",
        "created_at",
        "updated_at",
    )

    # Existing user details
    fieldsets = (
        ("Account Information", {
            "fields": (
                "id",
                "email",
                "password",
            )
        }),

        ("Personal Information", {
            "fields": (
                "full_name",
                "phone",
            )
        }),

        ("Business Role & Approval", {
            "fields": (
                "role",
                "can_approve",
            )
        }),

        ("Access & Permissions", {
            "fields": (
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),

        ("System Information", {
            "fields": (
                "last_login",
                "created_at",
                "updated_at",
            )
        }),
    )

    # New user creation fields
    add_fieldsets = (
        ("Create New User", {
            "classes": ("wide",),
            "fields": (
                "email",
                "full_name",
                "phone",
                "role",
                "can_approve",
                "is_active",
                "is_staff",
                "password1",
                "password2",
            ),
        }),
    )