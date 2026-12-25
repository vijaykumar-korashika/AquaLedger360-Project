from datetime import timedelta
from django.utils import timezone
from rest_framework.test import APITestCase
from apps.accounts.models import User, Role
from .models import ShrimpGrade, DailyRate


def make_user(email, role):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role)


class RateTests(APITestCase):
    def setUp(self):
        self.owner = make_user("o@x.com", Role.OWNER)
        self.buyer = make_user("b@x.com", Role.PURCHASE_MANAGER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.grade = ShrimpGrade.objects.create(count_per_kg=30)
        self.today = timezone.localdate()

    def _rate(self, rate_type, value, date=None):
        return DailyRate.objects.create(
            grade=self.grade, rate_type=rate_type, rate_per_kg=value,
            effective_date=date or self.today, set_by=self.owner,
        )

    def test_owner_creates_rate(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post("/api/v1/rates/", {
            "grade": self.grade.id, "rate_type": "sell",
            "effective_date": str(self.today), "rate_per_kg": "420.00"})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["set_by"], self.owner.id)

    def test_purchase_manager_cannot_create_rate(self):
        self.client.force_authenticate(self.buyer)
        res = self.client.post("/api/v1/rates/", {
            "grade": self.grade.id, "rate_type": "purchase",
            "effective_date": str(self.today), "rate_per_kg": "300"})
        self.assertEqual(res.status_code, 403)

    def test_rate_visibility_by_type(self):
        self._rate("purchase", 300)
        self._rate("sell", 420, self.today + timedelta(days=1))
        self.client.force_authenticate(self.buyer)
        types = {r["rate_type"] for r in self.client.get("/api/v1/rates/").data["results"]}
        self.assertEqual(types, {"purchase"})
        self.client.force_authenticate(self.sales)
        types = {r["rate_type"] for r in self.client.get("/api/v1/rates/").data["results"]}
        self.assertEqual(types, {"sell"})

    def test_past_date_rejected(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post("/api/v1/rates/", {
            "grade": self.grade.id, "rate_type": "sell",
            "effective_date": str(self.today - timedelta(days=1)), "rate_per_kg": "400"})
        self.assertEqual(res.status_code, 400)

    def test_duplicate_rate_same_day_rejected(self):
        self._rate("sell", 400)
        self.client.force_authenticate(self.owner)
        res = self.client.post("/api/v1/rates/", {
            "grade": self.grade.id, "rate_type": "sell",
            "effective_date": str(self.today), "rate_per_kg": "410"})
        self.assertEqual(res.status_code, 400)

    def test_zero_rate_rejected(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post("/api/v1/rates/", {
            "grade": self.grade.id, "rate_type": "sell",
            "effective_date": str(self.today), "rate_per_kg": "0"})
        self.assertEqual(res.status_code, 400)

    def test_past_rate_is_locked(self):
        old = self._rate("sell", 380, self.today - timedelta(days=3))
        self.client.force_authenticate(self.owner)
        res = self.client.patch(f"/api/v1/rates/{old.id}/", {"rate_per_kg": "999"})
        self.assertEqual(res.status_code, 400)

    def test_current_returns_latest_effective_rate(self):
        self._rate("sell", 400, self.today - timedelta(days=2))
        self._rate("sell", 420, self.today)
        self._rate("sell", 450, self.today + timedelta(days=1))  # future, ignored
        self.client.force_authenticate(self.sales)
        res = self.client.get("/api/v1/rates/current/?rate_type=sell")
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]["rate_per_kg"], "420.00")