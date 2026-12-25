import threading
from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.catalog.models import ShrimpGrade
from apps.core.Execpetions import BusinessRuleError
from apps.parties.models import Farmer
from apps.purchasing import services as po_services
from .models import MovementType, StockBalance, StockLedger, Warehouse
from .services import post_movement

GRN = "/api/v1/goods-receipts/"


def make_user(email, role):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role)


@override_settings(PURCHASE_APPROVAL_LIMIT=Decimal("100000"), RECEIPT_TOLERANCE_PERCENT=Decimal("5"))
class InventoryBase(APITestCase):
    def setUp(self):
        self.owner = make_user("o@x.com", Role.OWNER)
        self.buyer = make_user("b@x.com", Role.PURCHASE_MANAGER)
        self.wh_mgr = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        self.sales = make_user("s@x.com", Role.SALES_MANAGER)
        self.accounts = make_user("a@x.com", Role.ACCOUNTS_MANAGER)
        self.farmer = Farmer.objects.create(name="Ravi", phone="9876543210", village="Bhimavaram")
        self.g30 = ShrimpGrade.objects.create(count_per_kg=30)
        self.g40 = ShrimpGrade.objects.create(count_per_kg=40)
        self.g50 = ShrimpGrade.objects.create(count_per_kg=50)  # never on the order
        self.wh = Warehouse.objects.create(name="Cold Store 1", warehouse_type="cold_storage")
        self.today = timezone.localdate()
        self.po = self.approved_po()

    def approved_po(self):
        order = po_services.create_purchase_order(
            user=self.buyer, farmer=self.farmer, purchase_date=self.today,
            items=[
                {"grade": self.g30, "quantity_kg": Decimal("100"), "rate_per_kg": Decimal("300")},
                {"grade": self.g40, "quantity_kg": Decimal("50"), "rate_per_kg": Decimal("350")},
            ])
        return po_services.submit_order(order, self.buyer)

    def item(self, grade, received, rejected="0"):
        return {"grade": str(grade.id), "received_kg": received, "rejected_kg": rejected}

    def receive(self, user, items, po=None, **over):
        data = {"purchase_order": str((po or self.po).id), "warehouse": str(self.wh.id),
                "received_date": str(self.today), "items": items}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(GRN, data, format="json")

    def balance(self, grade, wh=None):
        row = StockBalance.objects.filter(warehouse=wh or self.wh, grade=grade).first()
        return row.quantity_kg if row else Decimal("0")

    def stock(self, qty, user=None, grade=None, wh=None, mtype=MovementType.ADJUSTMENT_IN):
        return post_movement(warehouse=wh or self.wh, grade=grade or self.g30,
                             quantity_kg=Decimal(qty), movement_type=mtype,
                             user=user or self.wh_mgr)


class WarehouseTests(InventoryBase):
    def test_owner_creates_warehouse_with_code(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post("/api/v1/warehouses/", {"name": "Dry Store", "warehouse_type": "warehouse"})
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data["code"].startswith("WH-"))

    def test_warehouse_manager_cannot_create_warehouse(self):
        self.client.force_authenticate(self.wh_mgr)
        res = self.client.post("/api/v1/warehouses/", {"name": "Dry Store", "warehouse_type": "warehouse"})
        self.assertEqual(res.status_code, 403)

    def test_duplicate_name_rejected_and_sales_can_list(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post("/api/v1/warehouses/", {"name": "Cold Store 1", "warehouse_type": "cold_storage"})
        self.assertEqual(res.status_code, 400)
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get("/api/v1/warehouses/").status_code, 200)


class ReceivingTests(InventoryBase):
    def test_receipt_posts_stock_and_ledger(self):
        res = self.receive(self.wh_mgr, [self.item(self.g30, "100")])
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["grn_number"], "GRN-0001")
        self.assertEqual(self.balance(self.g30), Decimal("100"))
        row = StockLedger.objects.get()
        self.assertEqual(row.movement_type, MovementType.PURCHASE_RECEIPT)
        self.assertEqual(row.balance_after, Decimal("100"))
        self.assertEqual(str(row.reference_id), res.data["id"])

    def test_rejected_quantity_is_not_stocked(self):
        res = self.receive(self.wh_mgr, [self.item(self.g30, "100", "10")])
        self.assertEqual(res.data["items"][0]["accepted_kg"], "90.00")
        self.assertEqual(self.balance(self.g30), Decimal("90"))

    def test_fully_rejected_item_posts_no_ledger_row(self):
        res = self.receive(self.wh_mgr, [self.item(self.g30, "10", "10")])
        self.assertEqual(res.status_code, 201)
        self.assertEqual(StockLedger.objects.count(), 0)

    def test_rejected_more_than_received_fails(self):
        res = self.receive(self.wh_mgr, [self.item(self.g30, "10", "11")])
        self.assertEqual(res.status_code, 400)

    def test_partial_receipts_accumulate_and_respect_tolerance(self):
        self.assertEqual(self.receive(self.wh_mgr, [self.item(self.g30, "60")]).status_code, 201)
        self.assertEqual(self.receive(self.wh_mgr, [self.item(self.g30, "45")]).status_code, 201)  # 105 = limit
        self.assertEqual(self.receive(self.wh_mgr, [self.item(self.g30, "1")]).status_code, 400)
        self.assertEqual(self.balance(self.g30), Decimal("105"))

    def test_grade_not_on_order_rejected(self):
        self.assertEqual(self.receive(self.wh_mgr, [self.item(self.g50, "10")]).status_code, 400)

    def test_unapproved_order_cannot_be_received(self):
        draft = po_services.create_purchase_order(
            user=self.buyer, farmer=self.farmer, purchase_date=self.today,
            items=[{"grade": self.g30, "quantity_kg": Decimal("10"), "rate_per_kg": Decimal("300")}])
        res = self.receive(self.wh_mgr, [self.item(self.g30, "10")], po=draft)
        self.assertEqual(res.status_code, 400)

    def test_inactive_warehouse_rejected(self):
        self.wh.is_active = False
        self.wh.save()
        self.assertEqual(self.receive(self.wh_mgr, [self.item(self.g30, "10")]).status_code, 400)

    def test_future_received_date_rejected(self):
        res = self.receive(self.wh_mgr, [self.item(self.g30, "10")],
                           received_date=str(self.today + timedelta(days=1)))
        self.assertEqual(res.status_code, 400)

    def test_purchase_manager_can_view_but_not_create_receipts(self):
        self.assertEqual(self.receive(self.buyer, [self.item(self.g30, "10")]).status_code, 403)
        self.receive(self.wh_mgr, [self.item(self.g30, "10")])
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get(GRN).status_code, 200)

    def test_sales_cannot_see_receipts(self):
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(GRN).status_code, 403)

    def test_cancel_receipt_reverses_stock(self):
        rid = self.receive(self.wh_mgr, [self.item(self.g30, "100")]).data["id"]
        res = self.client.post(f"{GRN}{rid}/cancel/", {"reason": "Wrong weight"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "cancelled")
        self.assertEqual(self.balance(self.g30), Decimal("0"))
        self.assertEqual(StockLedger.objects.count(), 2)

    def test_cancel_requires_reason(self):
        rid = self.receive(self.wh_mgr, [self.item(self.g30, "100")]).data["id"]
        self.assertEqual(self.client.post(f"{GRN}{rid}/cancel/", {}, format="json").status_code, 400)

    def test_cancel_blocked_when_stock_already_used(self):
        rid = self.receive(self.wh_mgr, [self.item(self.g30, "100")]).data["id"]
        self.stock("-30", mtype=MovementType.SALE_ISSUE)
        res = self.client.post(f"{GRN}{rid}/cancel/", {"reason": "Oops"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.balance(self.g30), Decimal("70"))
        self.assertEqual(StockLedger.objects.count(), 2)  # nothing half-reversed

    def test_order_with_receipt_cannot_be_cancelled(self):
        self.receive(self.wh_mgr, [self.item(self.g30, "10")])
        self.client.force_authenticate(self.owner)
        res = self.client.post(f"/api/v1/purchase-orders/{self.po.id}/cancel/",
                               {"reason": "Changed mind"}, format="json")
        self.assertEqual(res.status_code, 400)


class LedgerTests(InventoryBase):
    def test_ledger_rows_are_append_only(self):
        row = self.stock("10")
        row.quantity_kg = Decimal("99")
        with self.assertRaises(NotImplementedError):
            row.save()
        with self.assertRaises(NotImplementedError):
            row.delete()
        with self.assertRaises(NotImplementedError):
            StockLedger.objects.all().delete()
        with self.assertRaises(NotImplementedError):
            StockLedger.objects.all().update(remark="tampered")

    def test_stock_cannot_go_negative(self):
        with self.assertRaises(BusinessRuleError):
            self.stock("-10", mtype=MovementType.SALE_ISSUE)
        self.assertEqual(StockLedger.objects.count(), 0)

    def test_sales_sees_stock_but_not_ledger(self):
        self.stock("10")
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get("/api/v1/stock/").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/stock-ledger/").status_code, 403)

    def test_accounts_can_view_ledger(self):
        self.stock("10")
        self.client.force_authenticate(self.accounts)
        self.assertEqual(self.client.get("/api/v1/stock-ledger/").status_code, 200)

    def test_summary_totals_across_warehouses(self):
        other = Warehouse.objects.create(name="Cold Store 2", warehouse_type="cold_storage")
        self.stock("100")
        self.stock("30", wh=other)
        self.client.force_authenticate(self.wh_mgr)
        rows = self.client.get("/api/v1/stock/summary/").data
        self.assertEqual(rows[0]["grade_count"], 30)
        self.assertEqual(rows[0]["total_kg"], Decimal("130"))


class ConcurrencyTests(TransactionTestCase):
    def test_parallel_issues_never_oversell(self):
        user = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        wh = Warehouse.objects.create(name="Cold Store 1", warehouse_type="cold_storage")
        grade = ShrimpGrade.objects.create(count_per_kg=30)
        post_movement(warehouse=wh, grade=grade, quantity_kg=Decimal("100"),
                      movement_type=MovementType.PURCHASE_RECEIPT, user=user)
        results, barrier = [], threading.Barrier(2)

        def issue():
            try:
                barrier.wait()
                post_movement(warehouse=wh, grade=grade, quantity_kg=Decimal("-60"),
                              movement_type=MovementType.SALE_ISSUE, user=user)
                results.append("ok")
            except BusinessRuleError:
                results.append("rejected")
            finally:
                connection.close()

        threads = [threading.Thread(target=issue) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sorted(results), ["ok", "rejected"])
        self.assertEqual(StockBalance.objects.get(warehouse=wh, grade=grade).quantity_kg,
                         Decimal("40"))