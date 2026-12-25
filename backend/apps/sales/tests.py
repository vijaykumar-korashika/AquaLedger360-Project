import threading
from decimal import Decimal

from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.catalog.models import DailyRate, ShrimpGrade
from apps.core.Execpetions import BusinessRuleError
from apps.inventory.models import MovementType, StockBalance, Warehouse
from apps.inventory.services import post_movement
from apps.parties.models import Customer
from . import services
from .models import SalesOrder

URL = "/api/v1/sales-orders/"


def make_user(email, role):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role)


@override_settings(SALES_MAX_DISCOUNT_PERCENT=Decimal("2"))
class SalesBase(APITestCase):
    def setUp(self):
        self.owner = make_user("o@x.com", Role.OWNER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.sales2 = make_user("s2@x.com", Role.SALES_MANAGER)
        self.wh_mgr = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        self.accounts = make_user("a@x.com", Role.ACCOUNTS_MANAGER)
        self.delivery = make_user("d@x.com", Role.DELIVERY_MANAGER)
        self.buyer = make_user("b@x.com", Role.PURCHASE_MANAGER)
        self.customer = Customer.objects.create(
            name="Sea Foods", phone="9123456780", customer_type="wholesale")
        self.g30 = ShrimpGrade.objects.create(count_per_kg=30)
        self.g40 = ShrimpGrade.objects.create(count_per_kg=40)
        self.wh = Warehouse.objects.create(name="Cold Store 1", warehouse_type="cold_storage")
        self.today = timezone.localdate()
        DailyRate.objects.create(grade=self.g30, rate_type="sell", rate_per_kg="400",
                                 effective_date=self.today, set_by=self.owner)
        post_movement(warehouse=self.wh, grade=self.g30, quantity_kg=Decimal("100"),
                      movement_type=MovementType.ADJUSTMENT_IN, user=self.wh_mgr)

    def line(self, qty="10", rate=None, grade=None):
        data = {"grade": str((grade or self.g30).id), "warehouse": str(self.wh.id),
                "quantity_kg": qty}
        if rate:
            data["rate_per_kg"] = rate
        return data

    def create(self, user, items=None, **over):
        data = {"customer": str(self.customer.id),
                "items": items if items is not None else [self.line()]}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(URL, data, format="json")

    def act(self, user, order_id, action, data=None):
        self.client.force_authenticate(user)
        return self.client.post(f"{URL}{order_id}/{action}/", data or {}, format="json")

    def order(self, qty="10", rate=None):
        return self.create(self.sales, items=[self.line(qty, rate)]).data["id"]

    def confirmed(self, qty="10", rate=None):
        oid = self.order(qty, rate)
        self.act(self.sales, oid, "submit")
        return oid

    def balance(self):
        return StockBalance.objects.get(warehouse=self.wh, grade=self.g30)


class SalesCreateTests(SalesBase):
    def test_create_uses_daily_selling_rate(self):
        res = self.create(self.sales)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["order_number"], "SO-0001")
        self.assertEqual(res.data["status"], "draft")
        self.assertEqual(res.data["items"][0]["rate_per_kg"], "400.00")
        self.assertEqual(res.data["total_amount"], "4000.00")
        self.assertEqual(self.balance().reserved_kg, Decimal("0"))

    def test_custom_rate_is_stored_beside_list_rate(self):
        res = self.create(self.sales, items=[self.line("10", "390")])
        self.assertEqual(res.data["items"][0]["list_rate"], "400.00")
        self.assertEqual(res.data["total_amount"], "3900.00")

    def test_missing_selling_rate_fails(self):
        res = self.create(self.sales, items=[self.line("10", grade=self.g40)])
        self.assertEqual(res.status_code, 400)

    def test_inactive_customer_rejected(self):
        self.customer.is_active = False
        self.customer.save()
        self.assertEqual(self.create(self.sales).status_code, 400)

    def test_empty_and_duplicate_lines_rejected(self):
        self.assertEqual(self.create(self.sales, items=[]).status_code, 400)
        dup = [self.line("5"), self.line("5")]
        self.assertEqual(self.create(self.sales, items=dup).status_code, 400)

    def test_access_control(self):
        self.assertEqual(self.create(self.accounts).status_code, 403)
        self.create(self.sales)
        self.client.force_authenticate(self.accounts)
        self.assertEqual(self.client.get(URL).status_code, 200)
        for user in (self.delivery, self.buyer):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(URL).status_code, 403)


class SalesWorkflowTests(SalesBase):
    def test_normal_order_confirms_and_reserves_stock(self):
        oid = self.order()
        res = self.act(self.sales, oid, "submit")
        self.assertEqual(res.data["status"], "confirmed")
        self.assertTrue(res.data["auto_approved"])
        self.assertEqual(self.balance().quantity_kg, Decimal("100"))
        self.assertEqual(self.balance().reserved_kg, Decimal("10"))
        self.client.force_authenticate(self.sales)
        stock = self.client.get("/api/v1/stock/").data["results"][0]
        self.assertEqual(stock["available_kg"], "90.00")

    def test_insufficient_stock_blocks_confirmation(self):
        oid = self.order("150")
        self.assertEqual(self.act(self.sales, oid, "submit").status_code, 400)
        self.assertEqual(self.balance().reserved_kg, Decimal("0"))
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(f"{URL}{oid}/").data["status"], "draft")

    def test_second_order_sees_reduced_availability(self):
        self.confirmed("60")
        too_much = self.order("50")
        self.assertEqual(self.act(self.sales, too_much, "submit").status_code, 400)
        fits = self.order("40")
        self.assertEqual(self.act(self.sales, fits, "submit").data["status"], "confirmed")
        self.assertEqual(self.balance().reserved_kg, Decimal("100"))

    def test_small_discount_auto_confirms(self):
        oid = self.order("10", "393")  # floor is 392
        self.assertEqual(self.act(self.sales, oid, "submit").data["status"], "confirmed")

    def test_big_discount_needs_owner_approval(self):
        oid = self.order("10", "380")
        res = self.act(self.sales, oid, "submit")
        self.assertEqual(res.data["status"], "pending_approval")
        self.assertIn("below the allowed minimum", res.data["approval_reason"])
        self.assertEqual(self.balance().reserved_kg, Decimal("0"))
        self.assertEqual(self.act(self.sales, oid, "approve").status_code, 403)
        res = self.act(self.owner, oid, "approve")
        self.assertEqual(res.data["status"], "confirmed")
        self.assertEqual(res.data["approved_by"], self.owner.id)
        self.assertEqual(self.balance().reserved_kg, Decimal("10"))

    def test_credit_limit_exceeded_needs_approval(self):
        self.customer.credit_limit = Decimal("5000")
        self.customer.save()
        self.assertEqual(self.confirmed("10") and self.balance().reserved_kg, Decimal("10"))
        oid = self.order("5")  # 4000 outstanding + 2000 > 5000
        res = self.act(self.sales, oid, "submit")
        self.assertEqual(res.data["status"], "pending_approval")
        self.assertIn("Credit limit", res.data["approval_reason"])

    def test_payment_reduces_credit_exposure(self):
        self.customer.credit_limit = Decimal("5000")
        self.customer.save()
        first = self.confirmed("10")
        SalesOrder.objects.filter(pk=first).update(amount_paid=Decimal("4000"))
        oid = self.order("5")
        self.assertEqual(self.act(self.sales, oid, "submit").data["status"], "confirmed")

    def test_reject_requires_reason_and_reserves_nothing(self):
        oid = self.order("10", "380")
        self.act(self.sales, oid, "submit")
        self.assertEqual(self.act(self.owner, oid, "reject", {}).status_code, 400)
        res = self.act(self.owner, oid, "reject", {"reason": "Price too low"})
        self.assertEqual(res.data["status"], "rejected")
        self.assertEqual(self.balance().reserved_kg, Decimal("0"))

    def test_approval_fails_if_stock_was_taken_meanwhile(self):
        pending = self.order("10", "380")
        self.act(self.sales, pending, "submit")
        self.confirmed("95")
        self.assertEqual(self.act(self.owner, pending, "approve").status_code, 400)
        self.assertEqual(self.balance().reserved_kg, Decimal("95"))
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f"{URL}{pending}/").data["status"], "pending_approval")

    def test_cancel_confirmed_needs_approver_and_releases_stock(self):
        oid = self.confirmed("10")
        self.assertEqual(self.act(self.sales, oid, "cancel", {"reason": "x"}).status_code, 403)
        res = self.act(self.owner, oid, "cancel", {"reason": "Customer withdrew"})
        self.assertEqual(res.data["status"], "cancelled")
        self.assertEqual(self.balance().reserved_kg, Decimal("0"))

    def test_cancel_twice_does_not_double_release(self):
        oid = self.confirmed("10")
        self.act(self.owner, oid, "cancel", {"reason": "x"})
        self.assertEqual(self.act(self.owner, oid, "cancel", {"reason": "y"}).status_code, 400)
        self.assertEqual(self.balance().reserved_kg, Decimal("0"))

    def test_creator_cancels_draft_with_reason(self):
        oid = self.order()
        self.assertEqual(self.act(self.sales, oid, "cancel", {}).status_code, 400)
        res = self.act(self.sales, oid, "cancel", {"reason": "Entered twice"})
        self.assertEqual(res.data["status"], "cancelled")
        self.assertEqual(self.act(self.sales, oid, "submit").status_code, 400)

    def test_only_creator_can_edit_draft_and_only_in_draft(self):
        oid = self.order()
        self.client.force_authenticate(self.sales2)
        self.assertEqual(self.client.patch(f"{URL}{oid}/", {"notes": "x"}, format="json").status_code, 403)
        self.act(self.sales, oid, "submit")
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.patch(f"{URL}{oid}/", {"notes": "x"}, format="json").status_code, 400)

    def test_update_replaces_items_and_recalculates(self):
        oid = self.order()
        self.client.force_authenticate(self.sales)
        res = self.client.patch(f"{URL}{oid}/", {"items": [self.line("20")]}, format="json")
        self.assertEqual(res.data["total_amount"], "8000.00")
        self.assertEqual(len(res.data["items"]), 1)

    def test_status_history_is_recorded(self):
        oid = self.order()
        res = self.act(self.sales, oid, "submit")
        self.assertEqual([h["to_status"] for h in res.data["history"]], ["draft", "confirmed"])


class ReservationProtectionTests(SalesBase):
    def adjust_out(self, qty):
        self.client.force_authenticate(self.wh_mgr)
        data = {"warehouse": str(self.wh.id), "grade": str(self.g30.id), "direction": "out",
                "reason": "stock_count", "quantity_kg": qty, "remark": "Stock take correction"}
        adj_id = self.client.post("/api/v1/stock-adjustments/", data, format="json").data["id"]
        self.client.force_authenticate(self.owner)
        return self.client.post(f"/api/v1/stock-adjustments/{adj_id}/approve/", {}, format="json")

    def _approve(self, adj_id):
        self.client.force_authenticate(self.owner)
        return self.client.post(f"/api/v1/stock-adjustments/{adj_id}/approve/", {}, format="json")

    def test_reserved_stock_cannot_be_adjusted_away(self):
        self.confirmed("10")  # 10 kg reserved, 90 kg free
        self.assertEqual(self.adjust_out("91").status_code, 400)
        self.assertEqual(self.adjust_out("90").status_code, 200)
        self.assertEqual(self.balance().quantity_kg, Decimal("10"))

    def test_reserved_stock_cannot_be_transferred(self):
        self.confirmed("10")
        other = Warehouse.objects.create(name="Cold Store 2", warehouse_type="cold_storage")
        self.client.force_authenticate(self.wh_mgr)
        res = self.client.post("/api/v1/stock-transfers/", {
            "from_warehouse": str(self.wh.id), "to_warehouse": str(other.id),
            "transfer_date": str(self.today),
            "items": [{"grade": str(self.g30.id), "quantity_kg": "95"}]}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.balance().quantity_kg, Decimal("100"))


class ReservationConcurrencyTests(TransactionTestCase):
    def test_parallel_confirmations_never_oversell(self):
        owner = make_user("o@x.com", Role.OWNER)
        sales = make_user("s@x.com", Role.SALES_MANAGER)
        wh_mgr = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        customer = Customer.objects.create(name="Sea Foods", phone="9123456780",
                                           customer_type="wholesale")
        grade = ShrimpGrade.objects.create(count_per_kg=30)
        wh = Warehouse.objects.create(name="Cold Store 1", warehouse_type="cold_storage")
        DailyRate.objects.create(grade=grade, rate_type="sell", rate_per_kg="400",
                                 effective_date=timezone.localdate(), set_by=owner)
        post_movement(warehouse=wh, grade=grade, quantity_kg=Decimal("100"),
                      movement_type=MovementType.ADJUSTMENT_IN, user=wh_mgr)
        orders = [services.create_sales_order(
            user=sales, customer=customer,
            items=[{"grade": grade, "warehouse": wh, "quantity_kg": Decimal("60")}])
            for _ in range(2)]
        results, barrier = [], threading.Barrier(2)

        def confirm(order):
            try:
                barrier.wait()
                services.submit_order(order, sales)
                results.append("ok")
            except BusinessRuleError:
                results.append("rejected")
            finally:
                connection.close()

        threads = [threading.Thread(target=confirm, args=(o,)) for o in orders]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sorted(results), ["ok", "rejected"])
        self.assertEqual(StockBalance.objects.get(warehouse=wh, grade=grade).reserved_kg,
                         Decimal("60"))