from rest_framework.test import APIClient, APITestCase

from apps.audit.models import AuditLog
from .models import Role, User

USERS = "/api/v1/users/"
CHANGE = "/api/v1/auth/change-password/"
REFRESH = "/api/v1/auth/refresh/"


def make_user(email, role, password="pass12345"):
    return User.objects.create_user(email, password, full_name=email, role=role)


class UserAdminBase(APITestCase):
    def setUp(self):
        self.admin = make_user("sa@x.com", Role.SUPER_ADMIN)
        self.owner = make_user("o@x.com", Role.OWNER)
        self.owner2 = make_user("o2@x.com", Role.OWNER)
        self.buyer = make_user("b@x.com", Role.PURCHASE_MANAGER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)

    def as_user(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def login(self, email, password="pass12345"):
        return APIClient().post("/api/v1/auth/login/", {"email": email, "password": password}, format="json")

    def payload(self, **over):
        data = {"email": "New@X.com", "full_name": "New Person", "role": "sales_manager", "phone": ""}
        data.update(over)
        return data

    def refresh(self, token):
        return APIClient().post(REFRESH, {"refresh": token}, format="json")


class CreateAndScopeTests(UserAdminBase):
    def test_owner_creates_user_with_temporary_password(self):
        res = self.as_user(self.owner).post(USERS, self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["email"], "new@x.com")           # stored lowercase
        temp = res.data["temporary_password"]
        self.assertGreaterEqual(len(temp), 12)
        self.assertTrue(res.data["must_change_password"])
        login = self.login("new@x.com", temp)
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.data["user"]["must_change_password"])

    def test_role_limits(self):
        owner = self.as_user(self.owner)
        for role in ("owner", "super_admin"):
            self.assertEqual(owner.post(USERS, self.payload(role=role), format="json").status_code, 400)
        res = self.as_user(self.admin).post(USERS, self.payload(role="owner"), format="json")
        self.assertEqual(res.status_code, 201)

    def test_duplicate_email_is_caught_regardless_of_capitals(self):
        res = self.as_user(self.owner).post(USERS, self.payload(email="O@X.COM"), format="json")
        self.assertEqual(res.status_code, 400)

    def test_only_administrators_manage_users(self):
        for user in (self.sales, self.buyer):
            client = self.as_user(user)
            self.assertEqual(client.post(USERS, self.payload(), format="json").status_code, 403)
            self.assertEqual(client.get(USERS).status_code, 403)

    def test_each_administrator_sees_only_what_they_manage(self):
        owner_view = {u["email"] for u in self.as_user(self.owner).get(USERS).data["results"]}
        self.assertEqual(owner_view, {"o@x.com", "b@x.com", "s@x.com"})
        admin_view = {u["email"] for u in self.as_user(self.admin).get(USERS).data["results"]}
        self.assertEqual(len(admin_view), 5)
        owner = self.as_user(self.owner)
        self.assertEqual(owner.get(f"{USERS}{self.owner2.id}/").status_code, 404)
        self.assertEqual(owner.patch(f"{USERS}{self.admin.id}/", {"full_name": "x"}, format="json").status_code, 404)

    def test_accounts_cannot_be_deleted(self):
        res = self.as_user(self.owner).delete(f"{USERS}{self.buyer.id}/")
        self.assertEqual(res.status_code, 405)

    def test_roles_endpoint_lists_only_assignable_roles(self):
        owner_roles = {r["value"] for r in self.as_user(self.owner).get(f"{USERS}roles/").data}
        self.assertNotIn("owner", owner_roles)
        self.assertNotIn("super_admin", owner_roles)
        self.assertIn("sales_manager", owner_roles)
        admin_roles = {r["value"] for r in self.as_user(self.admin).get(f"{USERS}roles/").data}
        self.assertEqual(len(admin_roles), 9)


class EditAndProtectionTests(UserAdminBase):
    def test_cannot_change_own_role_or_deactivate_self(self):
        owner = self.as_user(self.owner)
        url = f"{USERS}{self.owner.id}/"
        self.assertEqual(owner.patch(url, {"role": "sales_manager"}, format="json").status_code, 400)
        self.assertEqual(owner.patch(url, {"is_active": False}, format="json").status_code, 400)
        res = owner.patch(url, {"full_name": "Renamed Owner", "role": "owner"}, format="json")
        self.assertEqual(res.status_code, 200)   # name change with the role unchanged is fine

    def test_owner_cannot_promote_someone_to_owner(self):
        res = self.as_user(self.owner).patch(f"{USERS}{self.buyer.id}/", {"role": "owner"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_last_active_owner_cannot_be_deactivated(self):
        self.owner2.is_active = False
        self.owner2.save()
        res = self.as_user(self.admin).patch(f"{USERS}{self.owner.id}/", {"is_active": False}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("last active", str(res.data))

    def test_deactivating_a_user_ends_their_sessions(self):
        tokens = self.login("b@x.com").data
        res = self.as_user(self.owner).patch(f"{USERS}{self.buyer.id}/", {"is_active": False}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.refresh(tokens["refresh"]).status_code, 401)
        self.assertEqual(self.login("b@x.com").status_code, 401)

    def test_changing_a_role_ends_their_sessions(self):
        tokens = self.login("b@x.com").data
        res = self.as_user(self.owner).patch(
            f"{USERS}{self.buyer.id}/", {"role": "warehouse_manager"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.refresh(tokens["refresh"]).status_code, 401)

    def test_role_and_status_changes_are_audited_with_the_actor(self):
        self.as_user(self.owner).patch(f"{USERS}{self.buyer.id}/", {"role": "warehouse_manager"}, format="json")
        log = AuditLog.objects.filter(entity_type="accounts.user", entity_id=str(self.buyer.id),
                                      action="update").latest("created_at")
        self.assertEqual(log.changes["role"], ["purchase_manager", "warehouse_manager"])


class ResetPasswordTests(UserAdminBase):
    def test_reset_issues_a_temporary_password_and_ends_old_sessions(self):
        old = self.login("b@x.com").data
        res = self.as_user(self.owner).post(f"{USERS}{self.buyer.id}/reset-password/")
        self.assertEqual(res.status_code, 200)
        temp = res.data["temporary_password"]
        self.assertEqual(self.login("b@x.com").status_code, 401)          # old password is dead
        fresh = self.login("b@x.com", temp)
        self.assertEqual(fresh.status_code, 200)
        self.assertTrue(fresh.data["user"]["must_change_password"])
        self.assertEqual(self.refresh(old["refresh"]).status_code, 401)
        self.assertTrue(AuditLog.objects.filter(
            entity_type="accounts.user", entity_id=str(self.buyer.id), changes__has_key="password").exists())

    def test_cannot_reset_own_password_this_way(self):
        res = self.as_user(self.owner).post(f"{USERS}{self.owner.id}/reset-password/")
        self.assertEqual(res.status_code, 400)

    def test_only_administrators_can_reset(self):
        res = self.as_user(self.sales).post(f"{USERS}{self.buyer.id}/reset-password/")
        self.assertEqual(res.status_code, 403)


class PasswordChangeTests(UserAdminBase):
    def forced_client(self):
        self.buyer.must_change_password = True
        self.buyer.save()
        login = self.login("b@x.com")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        return client, login.data["refresh"]

    def test_api_is_blocked_until_the_temporary_password_is_replaced(self):
        client, _ = self.forced_client()
        blocked = client.get("/api/v1/farmers/")
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(blocked.data["detail"].code, "password_change_required")
        self.assertEqual(client.get("/api/v1/auth/me/").status_code, 200)   # still allowed

        bad = [
            {"current_password": "pass12345", "new_password": "12345678"},       # only digits
            {"current_password": "wrong-one", "new_password": "Cleaner#Pass2026"},
            {"current_password": "pass12345", "new_password": "pass12345"},      # same as before
        ]
        for body in bad:
            self.assertEqual(client.post(CHANGE, body, format="json").status_code, 400)

        ok = client.post(CHANGE, {"current_password": "pass12345", "new_password": "Cleaner#Pass2026"}, format="json")
        self.assertEqual(ok.status_code, 200)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {ok.data['access']}")
        self.assertEqual(client.get("/api/v1/farmers/").status_code, 200)
        self.assertFalse(client.get("/api/v1/auth/me/").data["must_change_password"])

    def test_changing_password_ends_older_sessions_but_keeps_this_one(self):
        client, old_refresh = self.forced_client()
        ok = client.post(CHANGE, {"current_password": "pass12345", "new_password": "Cleaner#Pass2026"}, format="json")
        self.assertEqual(self.refresh(old_refresh).status_code, 401)
        self.assertEqual(self.refresh(ok.data["refresh"]).status_code, 200)

    def test_password_change_is_audited_without_the_password(self):
        client, _ = self.forced_client()
        client.post(CHANGE, {"current_password": "pass12345", "new_password": "Cleaner#Pass2026"}, format="json")
        log = AuditLog.objects.filter(entity_type="accounts.user", entity_id=str(self.buyer.id),
                                      changes__has_key="password").latest("created_at")
        self.assertEqual(log.changes["password"], ["(hidden)", "changed by the user"])
        self.assertNotIn("Cleaner", str(log.changes))