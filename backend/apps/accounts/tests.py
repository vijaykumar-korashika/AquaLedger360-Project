from rest_framework.test import APITestCase
from .models import User, Role
from .permissions import ROLE_PERMISSIONS
from .permissions import HasRolePermission, user_permissions, ROLE_PERMISSIONS


class RbacTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("a@x.com", "pass12345", full_name="A", role=Role.SUPER_ADMIN)
        self.buyer = User.objects.create_user("b@x.com", "pass12345", full_name="B", role=Role.PURCHASE_MANAGER)

    def test_admin_can_list_users(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get("/api/v1/users/").status_code, 200)

    def test_purchase_manager_cannot_list_users(self):
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get("/api/v1/users/").status_code, 403)






from django.test import TestCase
from django.contrib.auth import get_user_model

from .models import Role

User = get_user_model()


class UserModelTests(TestCase):

    def test_create_user(self):
        user = User.objects.create_user(
            email="test@example.com",
            password="Test@12345",
            full_name="Test User",
            role=Role.CUSTOMER,
        )

        self.assertEqual(user.email, "test@example.com")
        self.assertEqual(user.full_name, "Test User")
        self.assertEqual(user.role, Role.CUSTOMER)
        self.assertTrue(user.check_password("Test@12345"))
        self.assertFalse(user.is_superuser)

    def test_create_superuser(self):
        admin = User.objects.create_superuser(
            email="admin@example.com",
            password="Admin@12345",
            full_name="Super Admin",
        )

        self.assertEqual(admin.role, Role.SUPER_ADMIN)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)



from apps.accounts.permissions import user_permissions


class AuthTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "s@x.com", "pass12345", full_name="Sales", role=Role.SALES_MANAGER
        )

    def test_login_returns_tokens_role_and_permissions(self):
        res = self.client.post("/api/v1/auth/login/",
                               {"email": "s@x.com", "password": "pass12345"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)
        self.assertEqual(res.data["user"]["role"], Role.SALES_MANAGER)
        self.assertIn("sales.create", res.data["user"]["permissions"])

    def test_wrong_password_rejected(self):
        res = self.client.post("/api/v1/auth/login/",
                               {"email": "s@x.com", "password": "wrong"})
        self.assertEqual(res.status_code, 401)

    def test_me_requires_authentication(self):
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 401)

    def test_me_returns_own_profile(self):
        self.client.force_authenticate(self.user)
        res = self.client.get("/api/v1/auth/me/")
        self.assertEqual(res.data["email"], "s@x.com")

    def test_logout_blacklists_refresh_token(self):
        login = self.client.post("/api/v1/auth/login/",
                                 {"email": "s@x.com", "password": "pass12345"})
        refresh = login.data["refresh"]
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post("/api/v1/auth/logout/", {"refresh": refresh}).status_code, 205)
        self.client.force_authenticate(None)
        res = self.client.post("/api/v1/auth/refresh/", {"refresh": refresh})
        self.assertEqual(res.status_code, 401)


class PermissionMapTests(APITestCase):
    def test_approval_needs_can_approve_flag(self):
        acct = User.objects.create_user("c@x.com", "pass12345", full_name="C",
                                        role=Role.ACCOUNTS_MANAGER)
        self.assertNotIn("finance.approve", user_permissions(acct))

    def test_owner_always_has_approvals(self):
        owner = User.objects.create_user("o@x.com", "pass12345", full_name="O", role=Role.OWNER)
        self.assertIn("purchase.approve", user_permissions(owner))

    def test_super_admin_has_no_business_data_access(self):
        admin = User.objects.create_user("sa@x.com", "pass12345", full_name="SA",
                                         role=Role.SUPER_ADMIN)
        perms = user_permissions(admin)
        self.assertNotIn("finance.view", perms)
        self.assertNotIn("purchase.view", perms)

    def test_unknown_viewset_action_denied_by_default(self):
        buyer = User.objects.create_user("b2@x.com", "pass12345", full_name="B",
                                         role=Role.PURCHASE_MANAGER)
        self.client.force_authenticate(buyer)
        self.assertEqual(self.client.post("/api/v1/users/", {}).status_code, 403)



class RoleCodeRegressionTests(APITestCase):
    EXPECTED = {
        Role.OWNER: {"inventory.manage", "inventory.approve", "warehouse.manage",
                     "ledger.view", "receipt.view"},
        Role.WAREHOUSE_MANAGER: {"inventory.view", "inventory.manage", "ledger.view",
                                 "receipt.view"},
        Role.ACCOUNTS_MANAGER: {"inventory.view", "ledger.view", "receipt.view"},
        Role.PURCHASE_MANAGER: {"receipt.view"},
    }

    def test_roles_have_required_inventory_codes(self):
        for role, codes in self.EXPECTED.items():
            missing = codes - ROLE_PERMISSIONS[role]
            self.assertFalse(missing, f"{role} is missing {missing}")