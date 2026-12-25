from decimal import Decimal

from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from .models import Customer


def make_user(email, role):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role)


class CreditLimitActionTests(APITestCase):
    def setUp(self):
        self.accounts = make_user("a@x.com", Role.ACCOUNTS_MANAGER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.owner = make_user("o@x.com", Role.OWNER)
        self.customer = Customer.objects.create(name="Sea Foods", phone="9123456780",
                                                customer_type="wholesale")
        self.url = f"/api/v1/customers/{self.customer.id}/credit-limit/"

    def test_accounts_can_set_credit_limit(self):
        self.client.force_authenticate(self.accounts)
        res = self.client.post(self.url, {"credit_limit": "50000"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["credit_limit"], "50000.00")
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.credit_limit, Decimal("50000"))

    def test_sales_cannot_set_credit_limit(self):
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.post(self.url, {"credit_limit": "50000"}, format="json").status_code, 403)

    def test_negative_or_missing_limit_rejected(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(self.url, {"credit_limit": "-1"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 400)

    def test_change_is_audited(self):
        self.client.force_authenticate(self.owner)
        self.client.post(self.url, {"credit_limit": "25000"}, format="json")
        log = AuditLog.objects.get(entity_type="parties.customer", action="update")
        self.assertEqual(log.changes, {"credit_limit": ["0.00", "25000.00"]})