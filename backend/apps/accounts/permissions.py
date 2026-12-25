
from rest_framework.permissions import BasePermission
from rest_framework.exceptions import PermissionDenied

from .models import Role
ROLE_PERMISSIONS = {
    Role.SUPER_ADMIN: {"user.view", "user.manage", "audit.view", "settings.manage"},
    Role.OWNER: {
        "user.view", "user.manage", "audit.view", "report.view",
        "purchase.view", "purchase.create", "purchase.approve",
        "inventory.view", "inventory.manage", "inventory.approve",
        "warehouse.manage", "receipt.view", "ledger.view",
        "sales.view", "sales.create", "sales.approve",
        "delivery.view", "delivery.manage",
        "finance.view", "finance.create", "finance.approve",
        "expense.view", "expense.create", "expense.approve", "expense.manage",
        "farmer.view", "farmer.manage",
        "customer.view", "customer.manage", "customer.credit.manage",
        "catalog.view", "catalog.manage",
        "rate.purchase.view", "rate.sell.view", "rate.manage",
    },
    Role.PURCHASE_MANAGER: {
        "purchase.view", "purchase.create", "farmer.view", "farmer.manage",
        "catalog.view", "rate.purchase.view", "receipt.view",
    },
    Role.WAREHOUSE_MANAGER: {
        "inventory.view", "inventory.manage", "purchase.view", "catalog.view",
        "receipt.view", "ledger.view", "delivery.view",
    },
    Role.SALES_MANAGER: {
        "sales.view", "sales.create", "inventory.view", "delivery.view",
        "customer.view", "customer.manage", "catalog.view", "rate.sell.view",
    },
    Role.ACCOUNTS_MANAGER: {
        "finance.view", "finance.create", "report.view", "sales.view", "purchase.view",
        "expense.view", "expense.create",
        "farmer.view", "customer.view", "customer.credit.manage", "catalog.view",
        "rate.purchase.view", "rate.sell.view",
        "inventory.view", "receipt.view", "ledger.view",
    },
    Role.DELIVERY_MANAGER: {
        "delivery.view", "delivery.manage", "customer.view", "catalog.view",
    },
    Role.CUSTOMER: {"portal.customer"},
    Role.FARMER: {"portal.farmer"},
}

# Approve actions need the role permission AND user.can_approve=True (the Owner is exempt)
APPROVAL_CODES = {"purchase.approve", "sales.approve", "finance.approve", "inventory.approve", "expense.approve"}


def user_permissions(user):
    """
    Return permissions assigned to the user's role.

    Approval permissions require can_approve=True,
    except for Owner.
    """

    permissions = set(ROLE_PERMISSIONS.get(user.role, set()))

    if user.role != Role.OWNER and not user.can_approve:
        permissions.difference_update(APPROVAL_CODES)

    return permissions


def ensure_creator_or_owner(obj, user):
    """
    Allow only the record creator or Owner to modify a record.
    """

    if not user.is_authenticated:
        raise PermissionDenied("Authentication is required.")

    if (
        obj.created_by_id != user.id
        and user.role != Role.OWNER
    ):
        raise PermissionDenied(
            "Only the creator or Owner can modify this record."
        )


class HasRolePermission(BasePermission):
    """
    Role-based permission class.

    Supports:
    - Single permission.
    - Multiple alternative permissions.
    - Wildcard action mapping.
    """

    def has_permission(self, request, view):

        user = request.user

        if not user or not user.is_authenticated:
            return False

        mapping = getattr(view, "required_permissions", {})

        action = getattr(view, "action", None)

        required = mapping.get(action)

        if required is None:
            required = mapping.get("*")

        if required is None:
            return False

        permissions = user_permissions(user)

        if isinstance(required, str):
            return required in permissions

        if isinstance(required, (tuple, list, set)):
            return bool(set(required) & permissions)

        return False


    # Business Role Contiue This Line


BUSINESS_ROLES = {
    Role.PURCHASE_MANAGER, Role.WAREHOUSE_MANAGER, Role.SALES_MANAGER,
    Role.ACCOUNTS_MANAGER, Role.DELIVERY_MANAGER, Role.CUSTOMER, Role.FARMER,
}

# Which roles each administrator may create, edit and see.
MANAGEABLE_ROLES = {
    Role.SUPER_ADMIN: set(Role.values),
    Role.OWNER: {role.value for role in BUSINESS_ROLES},
}


def manageable_roles(user):
    return MANAGEABLE_ROLES.get(user.role, set())