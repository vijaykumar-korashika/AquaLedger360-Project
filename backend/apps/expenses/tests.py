from datetime import timedelta
from decimal import Decimal

from django.test import override_settings

from apps.accounts.models import Role
from apps.sales.tests import SalesBase, make_user
from .models import ExpenseCategory

EXP = "/api/v1/expenses/"
CAT = "/api/v1/expense-categories/"


@override_settings(EXPENSE_APPROVAL_LIMIT=Decimal("10000"))
class ExpenseBase(SalesBase):
    def setUp(self):
        super().setUp()
        self.accounts2 = make_user("a2@x.com", Role.ACCOUNTS_MANAGER)
        self.category = ExpenseCategory.objects.create(name="Transport")

    def expense(self, user, amount="2500", **over):
        data = {"category": str(self.category.id), "amount": amount,
                "expense_date": str(self.today), "description": "Ice delivery", "mode": "cash"}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(EXP, data, format="json")

    def eact(self, user, expense_id, action, data=None):
        self.client.force_authenticate(user)
        return self.client.post(f"{EXP}{expense_id}/{action}/", data or {}, format="json")


class ExpenseCreateTests(ExpenseBase):
    def test_small_expense_is_auto_approved(self):
        res = self.expense(self.accounts)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["expense_number"], "EXP-0001")
        self.assertEqual(res.data["status"], "approved")
        self.assertTrue(res.data["auto_approved"])

    def test_large_expense_needs_owner_approval(self):
        res = self.expense(self.accounts, "25000")
        self.assertEqual(res.data["status"], "pending_approval")
        eid = res.data["id"]
        self.assertEqual(self.eact(self.accounts, eid, "approve").status_code, 403)
        done = self.eact(self.owner, eid, "approve")
        self.assertEqual(done.data["status"], "approved")
        self.assertEqual(done.data["approved_by"], self.owner.id)

    def test_reject_requires_reason(self):
        eid = self.expense(self.accounts, "25000").data["id"]
        self.assertEqual(self.eact(self.owner, eid, "reject", {}).status_code, 400)
        res = self.eact(self.owner, eid, "reject", {"reason": "No bill attached"})
        self.assertEqual(res.data["status"], "rejected")

    def test_validation_rules(self):
        self.assertEqual(self.expense(self.accounts, "0").status_code, 400)
        self.assertEqual(self.expense(self.accounts, expense_date=str(self.today + timedelta(days=1))).status_code, 400)
        self.assertEqual(self.expense(self.accounts, mode="upi").status_code, 400)
        self.assertEqual(self.expense(self.accounts, mode="upi", reference_no="UPI55").status_code, 201)
        self.category.is_active = False
        self.category.save()
        self.assertEqual(self.expense(self.accounts).status_code, 400)

    def test_expenses_cannot_be_edited(self):
        eid = self.expense(self.accounts).data["id"]
        self.client.force_authenticate(self.accounts)
        res = self.client.patch(f"{EXP}{eid}/", {"amount": "1"}, format="json")
        self.assertIn(res.status_code, (403, 405))


class ExpenseCancelTests(ExpenseBase):
    def test_creator_cancels_pending_with_reason(self):
        eid = self.expense(self.accounts, "25000").data["id"]
        self.assertEqual(self.eact(self.accounts, eid, "cancel", {}).status_code, 400)
        res = self.eact(self.accounts, eid, "cancel", {"reason": "Entered twice"})
        self.assertEqual(res.data["status"], "cancelled")

    def test_other_user_cannot_cancel_pending(self):
        eid = self.expense(self.accounts, "25000").data["id"]
        self.assertEqual(self.eact(self.accounts2, eid, "cancel", {"reason": "x"}).status_code, 403)

    def test_approved_expense_needs_approver_to_cancel(self):
        eid = self.expense(self.accounts).data["id"]
        self.assertEqual(self.eact(self.accounts, eid, "cancel", {"reason": "x"}).status_code, 403)
        res = self.eact(self.owner, eid, "cancel", {"reason": "Wrong amount"})
        self.assertEqual(res.data["status"], "cancelled")
        self.assertEqual(self.eact(self.owner, eid, "cancel", {"reason": "again"}).status_code, 400)


class ExpenseAccessTests(ExpenseBase):
    def test_access_control(self):
        self.assertEqual(self.expense(self.sales).status_code, 403)
        self.assertEqual(self.expense(self.wh_mgr).status_code, 403)
        self.expense(self.accounts)
        self.client.force_authenticate(self.accounts)
        self.assertEqual(self.client.get(EXP).status_code, 200)
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(EXP).status_code, 403)

    def test_only_owner_manages_categories(self):
        self.client.force_authenticate(self.accounts)
        self.assertEqual(self.client.post(CAT, {"name": "Rent"}, format="json").status_code, 403)
        self.assertEqual(self.client.get(CAT).status_code, 200)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(CAT, {"name": "Rent"}, format="json").status_code, 201)