from decimal import Decimal

from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.parties.models import Customer
from .context import get_actor
from .models import AuditLog

LOGS = "/api/v1/audit-logs/"


def make_user(email, role):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role)


class AuditTests(APITestCase):
    def setUp(self):
        self.owner = make_user("o@x.com", Role.OWNER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.admin = make_user("sa@x.com", Role.SUPER_ADMIN)

    def new_customer(self):
        return Customer.objects.create(name="Sea Foods", phone="9123456780",
                                       customer_type="wholesale")

    def test_creation_is_logged_with_values(self):
        customer = self.new_customer()
        log = AuditLog.objects.get(entity_type="parties.customer", action="create")
        self.assertEqual(log.entity_id, str(customer.id))
        self.assertEqual(log.changes["name"], [None, "Sea Foods"])

    def test_update_logs_only_changed_fields(self):
        customer = self.new_customer()
        customer.credit_limit = Decimal("5000")
        customer.save()
        log = AuditLog.objects.get(entity_type="parties.customer", action="update")
        self.assertEqual(log.changes, {"credit_limit": ["0.00", "5000.00"]})

    def test_unchanged_save_writes_nothing(self):
        customer = self.new_customer()
        customer.save()
        self.assertFalse(AuditLog.objects.filter(action="update").exists())

    def test_passwords_never_appear(self):
        self.sales.set_password("another-pass-123")
        self.sales.save()
        self.assertFalse(AuditLog.objects.filter(entity_type="accounts.user", action="update").exists())
        for log in AuditLog.objects.filter(entity_type="accounts.user"):
            self.assertNotIn("password", log.changes)

    def test_actor_and_ip_come_from_the_jwt(self):
        login = self.client.post("/api/v1/auth/login/",
                                 {"email": "s@x.com", "password": "pass12345"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        res = self.client.post("/api/v1/customers/", {
            "name": "New Co", "phone": "9000000002", "customer_type": "retail"}, format="json")
        self.assertEqual(res.status_code, 201)
        log = AuditLog.objects.get(entity_type="parties.customer", action="create")
        self.assertEqual(log.actor, self.sales)
        self.assertEqual(log.actor_email, "s@x.com")
        self.assertEqual(log.ip_address, "127.0.0.1")

    def test_actor_does_not_leak_after_a_request(self):
        login = self.client.post("/api/v1/auth/login/",
                                 {"email": "s@x.com", "password": "pass12345"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        self.client.get("/api/v1/customers/")
        self.assertIsNone(get_actor())
        self.new_customer()
        log = AuditLog.objects.get(entity_type="parties.customer", action="create")
        self.assertIsNone(log.actor)

    def test_log_is_append_only(self):
        self.new_customer()
        log = AuditLog.objects.filter(entity_type="parties.customer").first()
        log.action = "tampered"
        with self.assertRaises(NotImplementedError):
            log.save()
        with self.assertRaises(NotImplementedError):
            log.delete()
        with self.assertRaises(NotImplementedError):
            AuditLog.objects.all().delete()
        with self.assertRaises(NotImplementedError):
            AuditLog.objects.all().update(action="x")

    def test_access_and_super_admin_scope(self):
        self.new_customer()
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(LOGS).status_code, 403)
        self.client.force_authenticate(self.owner)
        owner_types = {r["entity_type"] for r in self.client.get(LOGS).data["results"]}
        self.assertIn("parties.customer", owner_types)
        self.client.force_authenticate(self.admin)
        admin_types = {r["entity_type"] for r in self.client.get(LOGS).data["results"]}
        self.assertEqual(admin_types, {"accounts.user"})

    def test_filter_by_entity(self):
        customer = self.new_customer()
        self.client.force_authenticate(self.owner)
        res = self.client.get(LOGS, {"entity_type": "parties.customer",
                                     "entity_id": str(customer.id)})
        self.assertEqual(res.data["count"], 1)