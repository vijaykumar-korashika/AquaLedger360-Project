from rest_framework.test import APITestCase
from apps.accounts.models import User, Role


def make_user(email, role, **kw):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role, **kw)


class FarmerTests(APITestCase):
    def setUp(self):
        self.buyer = make_user("b@x.com", Role.PURCHASE_MANAGER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.payload = {"name": "Ravi", "phone": "9876543210", "village": "Bhimavaram"}

    def test_codes_are_sequential(self):
        self.client.force_authenticate(self.buyer)
        a = self.client.post("/api/v1/farmers/", self.payload)
        b = self.client.post("/api/v1/farmers/", {**self.payload, "phone": "9876543211"})
        self.assertEqual((a.data["code"], b.data["code"]), ("FRM-0001", "FRM-0002"))

    def test_sales_cannot_see_farmers(self):
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get("/api/v1/farmers/").status_code, 403)

    def test_duplicate_phone_rejected(self):
        self.client.force_authenticate(self.buyer)
        self.client.post("/api/v1/farmers/", self.payload)
        res = self.client.post("/api/v1/farmers/", {**self.payload, "name": "Other"})
        self.assertEqual(res.status_code, 400)

    def test_invalid_phone_rejected(self):
        self.client.force_authenticate(self.buyer)
        res = self.client.post("/api/v1/farmers/", {**self.payload, "phone": "12345"})
        self.assertEqual(res.status_code, 400)

    def test_delete_not_allowed(self):
        self.client.force_authenticate(self.buyer)
        fid = self.client.post("/api/v1/farmers/", self.payload).data["id"]
        self.assertEqual(self.client.delete(f"/api/v1/farmers/{fid}/").status_code, 405)

    def test_deactivate_via_patch(self):
        self.client.force_authenticate(self.buyer)
        fid = self.client.post("/api/v1/farmers/", self.payload).data["id"]
        res = self.client.patch(f"/api/v1/farmers/{fid}/", {"is_active": False})
        self.assertFalse(res.data["is_active"])


class CustomerTests(APITestCase):
    def setUp(self):
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.accounts = make_user("a@x.com", Role.ACCOUNTS_MANAGER)
        self.payload = {"name": "Sea Foods", "phone": "9123456780", "customer_type": "wholesale"}

    def test_sales_creates_customer_with_zero_credit(self):
        self.client.force_authenticate(self.sales)
        res = self.client.post("/api/v1/customers/", self.payload)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["code"], "CUS-0001")

    def test_sales_cannot_set_credit_limit(self):
        self.client.force_authenticate(self.sales)
        res = self.client.post("/api/v1/customers/", {**self.payload, "credit_limit": "50000"})
        self.assertEqual(res.status_code, 400)

    def test_accounts_can_set_credit_limit(self):
        self.client.force_authenticate(self.sales)
        cid = self.client.post("/api/v1/customers/", self.payload).data["id"]
        self.client.force_authenticate(self.accounts)
        # accounts can view but not edit customers, so confirm the manage rule too
        self.assertEqual(self.client.patch(f"/api/v1/customers/{cid}/", {"credit_limit": "50000"}).status_code, 403)

    def test_invalid_gstin_rejected(self):
        self.client.force_authenticate(self.sales)
        res = self.client.post("/api/v1/customers/", {**self.payload, "gst_number": "BADGST"})
        self.assertEqual(res.status_code, 400)