from datetime import timedelta
from decimal import Decimal

from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import Role
from apps.expenses.tests import ExpenseBase
from apps.finance.tests import FinanceBase
from apps.parties.models import Customer, Farmer
from apps.purchasing import services as po_services
from apps.sales.models import SalesOrder
from apps.sales.tests import SalesBase
from .models import Notification
from .services import notify
from .tasks import (check_customers_over_limit, check_low_stock, cleanup_old_notifications,
                    daily_business_summary)

NOTES = "/api/v1/notifications/"


def titles(user):
    return list(Notification.objects.filter(recipient=user).values_list("title", flat=True))


class ApprovalNotificationTests(SalesBase):
    def test_discount_order_notifies_owner_only(self):
        oid = self.order("10", "380")
        self.act(self.sales, oid, "submit")
        note = Notification.objects.get(recipient=self.owner)
        self.assertEqual(note.category, "approval")
        self.assertEqual(note.title, "Sales order needs approval")
        self.assertEqual(note.entity_type, "sales.salesorder")
        self.assertEqual(note.entity_id, oid)
        self.assertEqual(titles(self.sales), [])
        self.assertEqual(titles(self.accounts), [])

    def test_auto_confirmed_order_notifies_nobody(self):
        self.confirmed("10")
        self.assertEqual(Notification.objects.count(), 0)

    def test_resaving_same_status_does_not_notify_again(self):
        oid = self.order("10", "380")
        self.act(self.sales, oid, "submit")
        order = SalesOrder.objects.get(pk=oid)
        order.notes = "just a note"
        order.save()
        self.assertEqual(Notification.objects.filter(recipient=self.owner).count(), 1)

    def test_stock_adjustment_request_notifies_owner(self):
        self.client.force_authenticate(self.wh_mgr)
        self.client.post("/api/v1/stock-adjustments/", {
            "warehouse": str(self.wh.id), "grade": str(self.g30.id), "direction": "out",
            "reason": "spoilage", "quantity_kg": "5", "remark": "Power cut, ice melted"},
            format="json")
        self.assertIn("Stock adjustment needs approval", titles(self.owner))

    def test_large_purchase_order_notifies_owner(self):
        farmer = Farmer.objects.create(name="Ravi", phone="9876543210", village="Bhimavaram")
        order = po_services.create_purchase_order(
            user=self.buyer, farmer=farmer, purchase_date=self.today,
            items=[{"grade": self.g30, "quantity_kg": Decimal("500"),
                    "rate_per_kg": Decimal("310")}])               # 1,55,000
        po_services.submit_order(order, self.buyer)
        self.assertIn("Purchase order needs approval", titles(self.owner))


class ExpenseNotificationTests(ExpenseBase):
    def test_large_expense_notifies_owner(self):
        self.expense(self.accounts, "25000")
        self.assertIn("Expense needs approval", titles(self.owner))


class PaymentNotificationTests(FinanceBase):
    @override_settings(FARMER_PAYMENT_APPROVAL_LIMIT=Decimal("10000"))
    def test_large_farmer_payment_notifies_owner(self):
        self.farmer_pay(self.accounts, "20000")
        self.assertIn("Payment needs approval", titles(self.owner))


class NotificationApiTests(SalesBase):
    def setUp(self):
        super().setUp()
        self.for_owner = notify([self.owner], category="system", title="For owner", message="a")[0]
        self.for_sales = notify([self.sales], category="system", title="For sales", message="b")[0]

    def test_users_see_only_their_own(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(NOTES).data["count"], 1)
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(NOTES).data["results"][0]["title"], "For sales")

    def test_unread_count_and_mark_read(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f"{NOTES}unread-count/").data["unread"], 1)
        res = self.client.post(f"{NOTES}{self.for_owner.id}/read/")
        self.assertTrue(res.data["is_read"])
        self.assertEqual(self.client.get(f"{NOTES}unread-count/").data["unread"], 0)

    def test_cannot_touch_someone_elses_notification(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(f"{NOTES}{self.for_sales.id}/read/").status_code, 404)
        self.assertEqual(self.client.get(f"{NOTES}{self.for_sales.id}/").status_code, 404)

    def test_mark_all_read_and_filter(self):
        notify([self.owner], category="system", title="Second", message="c")
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(NOTES, {"is_read": "false"}).data["count"], 2)
        self.assertEqual(self.client.post(f"{NOTES}read-all/").data["marked"], 2)
        self.assertEqual(self.client.get(NOTES, {"is_read": "false"}).data["count"], 0)

    def test_login_required(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(NOTES).status_code, 401)

    def test_only_owner_sets_reorder_level(self):
        url = f"/api/v1/grades/{self.g30.id}/"
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.patch(url, {"reorder_level_kg": "150"}, format="json").status_code, 403)
        self.client.force_authenticate(self.owner)
        res = self.client.patch(url, {"reorder_level_kg": "150"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["reorder_level_kg"], "150.00")


class ScheduledTaskTests(SalesBase):
    def set_level(self, kg):
        self.g30.reorder_level_kg = Decimal(kg)
        self.g30.save()

    def test_low_stock_alert_goes_to_owner_and_warehouse_once_a_day(self):
        self.set_level("150")                          # 100 kg available
        self.assertEqual(check_low_stock(), 1)
        self.assertEqual(titles(self.owner), ["Low stock: count 30"])
        self.assertEqual(titles(self.wh_mgr), ["Low stock: count 30"])
        self.assertEqual(titles(self.sales), [])
        self.assertEqual(check_low_stock(), 0)         # not repeated within 24 hours

    def test_no_alert_when_stock_is_enough_or_alerts_are_off(self):
        self.assertEqual(check_low_stock(), 0)         # level 0 = off
        self.set_level("50")
        self.assertEqual(check_low_stock(), 0)

    def test_reserved_stock_counts_against_availability(self):
        self.set_level("95")
        self.assertEqual(check_low_stock(), 0)         # 100 available
        self.confirmed("10")                           # 90 available
        self.assertEqual(check_low_stock(), 1)

    def test_over_credit_limit_alert(self):
        self.customer.credit_limit = Decimal("100000")
        self.customer.save()
        self.confirmed("10")                           # 4,000 outstanding
        Customer.objects.filter(pk=self.customer.pk).update(credit_limit=Decimal("1000"))
        self.assertEqual(check_customers_over_limit(), 1)
        self.assertTrue(titles(self.owner)[0].startswith("1 customer(s) over"))
        self.assertTrue(titles(self.accounts))
        self.assertEqual(check_customers_over_limit(), 0)   # once per day

    def test_daily_summary_goes_to_owner_once(self):
        self.assertEqual(daily_business_summary(), 1)
        note = Notification.objects.get(recipient=self.owner, category="summary")
        self.assertIn("Revenue", note.message)
        self.assertEqual(daily_business_summary(), 0)

    def test_cleanup_removes_only_old_read_notifications(self):
        old_read = notify([self.owner], category="system", title="old read", message="x")[0]
        old_unread = notify([self.owner], category="system", title="old unread", message="x")[0]
        recent_read = notify([self.owner], category="system", title="recent read", message="x")[0]
        long_ago = timezone.now() - timedelta(days=100)
        Notification.objects.filter(pk__in=[old_read.pk, old_unread.pk]).update(created_at=long_ago)
        Notification.objects.filter(pk__in=[old_read.pk, recent_read.pk]).update(is_read=True)
        self.assertEqual(cleanup_old_notifications(), 1)
        self.assertEqual(set(titles(self.owner)), {"old unread", "recent read"})