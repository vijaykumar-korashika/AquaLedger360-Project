from datetime import timedelta
from decimal import Decimal

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.catalog.models import DailyRate, ShrimpGrade
from apps.parties.models import Farmer

URL = "/api/v1/purchase-orders/"


def make_user(email, role):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role)


@override_settings(PURCHASE_APPROVAL_LIMIT=Decimal("100000"))
class PurchaseBase(APITestCase):
    def setUp(self):
        self.owner = make_user("o@x.com", Role.OWNER)
        self.buyer = make_user("b@x.com", Role.PURCHASE_MANAGER)
        self.buyer2 = make_user("b2@x.com", Role.PURCHASE_MANAGER)
        self.accounts = make_user("a@x.com", Role.ACCOUNTS_MANAGER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.farmer = Farmer.objects.create(name="Ravi", phone="9876543210", village="Bhimavaram")
        self.g30 = ShrimpGrade.objects.create(count_per_kg=30)
        self.g40 = ShrimpGrade.objects.create(count_per_kg=40)
        self.today = timezone.localdate()
        DailyRate.objects.create(grade=self.g30, rate_type="purchase", rate_per_kg="300",
                                 effective_date=self.today, set_by=self.owner)

    def payload(self, **over):
        data = {
            "farmer": str(self.farmer.id),
            "purchase_date": str(self.today),
            "items": [{"grade": str(self.g30.id), "quantity_kg": "100", "rate_per_kg": "310"}],
        }
        data.update(over)
        return data

    def create(self, user, **over):
        self.client.force_authenticate(user)
        return self.client.post(URL, self.payload(**over), format="json")

    def small_order(self, user=None):
        return self.create(user or self.buyer).data["id"]

    def big_order(self, user=None):
        items = [{"grade": str(self.g30.id), "quantity_kg": "500", "rate_per_kg": "310"}]  # 1,55,000
        return self.create(user or self.buyer, items=items).data["id"]

    def act(self, user, order_id, action, data=None):
        self.client.force_authenticate(user)
        return self.client.post(f"{URL}{order_id}/{action}/", data or {}, format="json")


class PurchaseCreateTests(PurchaseBase):
    def test_create_with_explicit_rate(self):
        res = self.create(self.buyer)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["po_number"], "PO-0001")
        self.assertEqual(res.data["status"], "draft")
        self.assertEqual(res.data["total_amount"], "31000.00")
        self.assertEqual(res.data["items"][0]["amount"], "31000.00")

    def test_missing_rate_uses_daily_rate(self):
        items = [{"grade": str(self.g30.id), "quantity_kg": "100"}]
        res = self.create(self.buyer, items=items)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["items"][0]["rate_per_kg"], "300.00")
        self.assertEqual(res.data["total_amount"], "30000.00")

    def test_missing_rate_without_daily_rate_fails(self):
        items = [{"grade": str(self.g40.id), "quantity_kg": "50"}]
        self.assertEqual(self.create(self.buyer, items=items).status_code, 400)

    def test_amount_is_rounded_to_two_places(self):
        items = [{"grade": str(self.g30.id), "quantity_kg": "33.33", "rate_per_kg": "7.77"}]
        res = self.create(self.buyer, items=items)
        self.assertEqual(res.data["items"][0]["amount"], "258.97")

    def test_future_date_rejected(self):
        res = self.create(self.buyer, purchase_date=str(self.today + timedelta(days=1)))
        self.assertEqual(res.status_code, 400)

    def test_duplicate_grade_rejected(self):
        item = {"grade": str(self.g30.id), "quantity_kg": "10", "rate_per_kg": "300"}
        self.assertEqual(self.create(self.buyer, items=[item, item]).status_code, 400)

    def test_empty_items_rejected(self):
        self.assertEqual(self.create(self.buyer, items=[]).status_code, 400)

    def test_inactive_farmer_rejected(self):
        self.farmer.is_active = False
        self.farmer.save()
        self.assertEqual(self.create(self.buyer).status_code, 400)

    def test_accounts_can_view_but_not_create(self):
        self.assertEqual(self.create(self.accounts).status_code, 403)
        self.create(self.buyer)
        self.client.force_authenticate(self.accounts)
        self.assertEqual(self.client.get(URL).status_code, 200)

    def test_sales_cannot_list(self):
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(URL).status_code, 403)


class PurchaseWorkflowTests(PurchaseBase):
    def test_small_order_is_auto_approved(self):
        oid = self.small_order()
        res = self.act(self.buyer, oid, "submit")
        self.assertEqual(res.data["status"], "approved")
        self.assertTrue(res.data["auto_approved"])

    def test_large_order_needs_owner_approval(self):
        oid = self.big_order()
        self.assertEqual(self.act(self.buyer, oid, "submit").data["status"], "pending_approval")
        self.assertEqual(self.act(self.buyer, oid, "approve").status_code, 403)
        res = self.act(self.owner, oid, "approve")
        self.assertEqual(res.data["status"], "approved")
        self.assertEqual(res.data["approved_by"], self.owner.id)
        self.assertFalse(res.data["auto_approved"])

    def test_cannot_approve_a_draft(self):
        oid = self.small_order()
        self.assertEqual(self.act(self.owner, oid, "approve").status_code, 400)

    def test_reject_requires_reason(self):
        oid = self.big_order()
        self.act(self.buyer, oid, "submit")
        self.assertEqual(self.act(self.owner, oid, "reject", {}).status_code, 400)
        res = self.act(self.owner, oid, "reject", {"reason": "Rate too high"})
        self.assertEqual(res.data["status"], "rejected")
        self.assertEqual(res.data["status_reason"], "Rate too high")

    def test_cannot_edit_after_submit(self):
        oid = self.small_order()
        self.act(self.buyer, oid, "submit")
        res = self.client.patch(f"{URL}{oid}/", {"notes": "late change"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_other_buyer_cannot_edit_draft(self):
        oid = self.small_order()
        self.client.force_authenticate(self.buyer2)
        res = self.client.patch(f"{URL}{oid}/", {"notes": "hijack"}, format="json")
        self.assertEqual(res.status_code, 403)

    def test_update_replaces_items_and_recalculates(self):
        oid = self.small_order()
        self.client.force_authenticate(self.buyer)
        items = [{"grade": str(self.g40.id), "quantity_kg": "10", "rate_per_kg": "400"}]
        res = self.client.patch(f"{URL}{oid}/", {"items": items}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["total_amount"], "4000.00")
        self.assertEqual(len(res.data["items"]), 1)

    def test_creator_cancels_own_draft_with_reason(self):
        oid = self.small_order()
        self.assertEqual(self.act(self.buyer, oid, "cancel", {}).status_code, 400)
        res = self.act(self.buyer, oid, "cancel", {"reason": "Farmer withdrew"})
        self.assertEqual(res.data["status"], "cancelled")

    def test_buyer_cannot_cancel_approved_but_owner_can(self):
        oid = self.small_order()
        self.act(self.buyer, oid, "submit")
        self.assertEqual(self.act(self.buyer, oid, "cancel", {"reason": "x"}).status_code, 403)
        res = self.act(self.owner, oid, "cancel", {"reason": "Quality issue"})
        self.assertEqual(res.data["status"], "cancelled")

    def test_cancelled_order_cannot_be_reopened(self):
        oid = self.small_order()
        self.act(self.buyer, oid, "cancel", {"reason": "x"})
        self.assertEqual(self.act(self.buyer, oid, "submit").status_code, 400)

    def test_status_history_is_recorded(self):
        oid = self.small_order()
        res = self.act(self.buyer, oid, "submit")
        history = res.data["history"]
        self.assertEqual([h["to_status"] for h in history], ["draft", "approved"])