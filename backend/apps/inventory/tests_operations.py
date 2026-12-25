import threading
from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone

from apps.accounts.models import Role
from apps.catalog.models import ShrimpGrade
from .models import MovementType, StockBalance, StockLedger, Warehouse
from .services import create_transfer, post_movement
from .tests import InventoryBase, make_user

TRF = "/api/v1/stock-transfers/"
ADJ = "/api/v1/stock-adjustments/"


class TransferTests(InventoryBase):
    def setUp(self):
        super().setUp()
        self.wh2 = Warehouse.objects.create(name="Cold Store 2", warehouse_type="cold_storage")
        self.stock("100")  # 100 kg of count 30 in Cold Store 1

    def transfer(self, user, items, **over):
        data = {"from_warehouse": str(self.wh.id), "to_warehouse": str(self.wh2.id),
                "transfer_date": str(self.today), "items": items}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(TRF, data, format="json")

    def line(self, grade, qty):
        return {"grade": str(grade.id), "quantity_kg": qty}

    def test_transfer_moves_stock_with_two_ledger_rows(self):
        res = self.transfer(self.wh_mgr, [self.line(self.g30, "40")])
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["transfer_number"], "TRF-0001")
        self.assertEqual(self.balance(self.g30), Decimal("60"))
        self.assertEqual(self.balance(self.g30, self.wh2), Decimal("40"))
        rows = StockLedger.objects.filter(reference_type="stock_transfer")
        self.assertEqual({r.movement_type for r in rows},
                         {MovementType.TRANSFER_OUT, MovementType.TRANSFER_IN})

    def test_transfer_beyond_stock_fails_and_changes_nothing(self):
        res = self.transfer(self.wh_mgr, [self.line(self.g30, "150")])
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.balance(self.g30), Decimal("100"))
        self.assertEqual(self.balance(self.g30, self.wh2), Decimal("0"))
        self.assertEqual(StockLedger.objects.count(), 1)

    def test_multi_grade_transfer_is_all_or_nothing(self):
        items = [self.line(self.g30, "10"), self.line(self.g40, "5")]  # no g40 stock
        self.assertEqual(self.transfer(self.wh_mgr, items).status_code, 400)
        self.assertEqual(self.balance(self.g30), Decimal("100"))
        self.assertEqual(self.balance(self.g30, self.wh2), Decimal("0"))

    def test_same_warehouse_rejected(self):
        res = self.transfer(self.wh_mgr, [self.line(self.g30, "10")],
                            to_warehouse=str(self.wh.id))
        self.assertEqual(res.status_code, 400)

    def test_inactive_destination_rejected(self):
        self.wh2.is_active = False
        self.wh2.save()
        self.assertEqual(self.transfer(self.wh_mgr, [self.line(self.g30, "10")]).status_code, 400)

    def test_future_date_and_duplicate_grade_rejected(self):
        future = str(self.today + timedelta(days=1))
        self.assertEqual(self.transfer(self.wh_mgr, [self.line(self.g30, "10")],
                                       transfer_date=future).status_code, 400)
        dup = [self.line(self.g30, "5"), self.line(self.g30, "5")]
        self.assertEqual(self.transfer(self.wh_mgr, dup).status_code, 400)

    def test_sales_cannot_create_or_view_transfers(self):
        self.assertEqual(self.transfer(self.sales, [self.line(self.g30, "10")]).status_code, 403)
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(TRF).status_code, 403)

    def test_warehouse_manager_can_list_transfers(self):
        self.transfer(self.wh_mgr, [self.line(self.g30, "10")])
        self.client.force_authenticate(self.wh_mgr)
        self.assertEqual(self.client.get(TRF).data["count"], 1)


class AdjustmentTests(InventoryBase):
    def setUp(self):
        super().setUp()
        self.stock("100")

    def adjust(self, user, **over):
        data = {"warehouse": str(self.wh.id), "grade": str(self.g30.id), "direction": "out",
                "reason": "spoilage", "quantity_kg": "5", "remark": "Power cut, ice melted"}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(ADJ, data, format="json")

    def act(self, user, adj_id, action, data=None):
        self.client.force_authenticate(user)
        return self.client.post(f"{ADJ}{adj_id}/{action}/", data or {}, format="json")

    def test_stock_changes_only_after_approval(self):
        created = self.adjust(self.wh_mgr)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["status"], "pending")
        self.assertEqual(self.balance(self.g30), Decimal("100"))
        res = self.act(self.owner, created.data["id"], "approve")
        self.assertEqual(res.data["status"], "approved")
        self.assertEqual(self.balance(self.g30), Decimal("95"))
        row = StockLedger.objects.first()
        self.assertEqual(row.movement_type, MovementType.WASTAGE)
        self.assertEqual(row.quantity_kg, Decimal("-5"))

    def test_movement_type_follows_reason_and_direction(self):
        a = self.adjust(self.wh_mgr, reason="stock_count", direction="out", quantity_kg="3")
        self.act(self.owner, a.data["id"], "approve")
        self.assertEqual(StockLedger.objects.first().movement_type, MovementType.ADJUSTMENT_OUT)
        b = self.adjust(self.wh_mgr, reason="stock_count", direction="in", quantity_kg="8")
        self.act(self.owner, b.data["id"], "approve")
        self.assertEqual(StockLedger.objects.first().movement_type, MovementType.ADJUSTMENT_IN)
        self.assertEqual(self.balance(self.g30), Decimal("105"))

    def test_warehouse_manager_cannot_approve(self):
        adj_id = self.adjust(self.wh_mgr).data["id"]
        self.assertEqual(self.act(self.wh_mgr, adj_id, "approve").status_code, 403)

    def test_decrease_beyond_stock_fails_and_stays_pending(self):
        adj_id = self.adjust(self.wh_mgr, quantity_kg="500").data["id"]
        self.assertEqual(self.act(self.owner, adj_id, "approve").status_code, 400)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f"{ADJ}{adj_id}/").data["status"], "pending")
        self.assertEqual(self.balance(self.g30), Decimal("100"))

    def test_reject_requires_reason_and_leaves_stock(self):
        adj_id = self.adjust(self.wh_mgr).data["id"]
        self.assertEqual(self.act(self.owner, adj_id, "reject", {}).status_code, 400)
        res = self.act(self.owner, adj_id, "reject", {"reason": "Not verified"})
        self.assertEqual(res.data["status"], "rejected")
        self.assertEqual(self.balance(self.g30), Decimal("100"))

    def test_cannot_approve_twice(self):
        adj_id = self.adjust(self.wh_mgr).data["id"]
        self.act(self.owner, adj_id, "approve")
        self.assertEqual(self.act(self.owner, adj_id, "approve").status_code, 400)
        self.assertEqual(self.balance(self.g30), Decimal("95"))

    def test_creator_can_cancel_pending_request(self):
        adj_id = self.adjust(self.wh_mgr).data["id"]
        res = self.act(self.wh_mgr, adj_id, "cancel", {"reason": "Entered by mistake"})
        self.assertEqual(res.data["status"], "cancelled")
        self.assertEqual(self.act(self.owner, adj_id, "approve").status_code, 400)

    def test_other_user_cannot_cancel(self):
        other = make_user("w2@x.com", Role.WAREHOUSE_MANAGER)
        adj_id = self.adjust(self.wh_mgr).data["id"]
        self.assertEqual(self.act(other, adj_id, "cancel", {"reason": "x"}).status_code, 403)

    def test_loss_reason_not_allowed_for_increase(self):
        res = self.adjust(self.wh_mgr, direction="in", reason="spoilage")
        self.assertEqual(res.status_code, 400)

    def test_remark_is_required(self):
        self.assertEqual(self.adjust(self.wh_mgr, remark="").status_code, 400)

    def test_accounts_can_view_but_not_create(self):
        self.assertEqual(self.adjust(self.accounts).status_code, 403)
        self.adjust(self.wh_mgr)
        self.client.force_authenticate(self.accounts)
        self.assertEqual(self.client.get(ADJ).status_code, 200)
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(ADJ).status_code, 403)

    def test_approved_adjustment_is_traceable_in_ledger(self):
        adj_id = self.adjust(self.wh_mgr).data["id"]
        self.act(self.owner, adj_id, "approve")
        self.client.force_authenticate(self.wh_mgr)
        res = self.client.get(f"/api/v1/stock-ledger/?reference_id={adj_id}")
        self.assertEqual(res.data["count"], 1)


class TransferConcurrencyTests(TransactionTestCase):
    def test_opposite_transfers_do_not_deadlock(self):
        user = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        a = Warehouse.objects.create(name="A", warehouse_type="cold_storage")
        b = Warehouse.objects.create(name="B", warehouse_type="cold_storage")
        grade = ShrimpGrade.objects.create(count_per_kg=30)
        for wh in (a, b):
            post_movement(warehouse=wh, grade=grade, quantity_kg=Decimal("100"),
                          movement_type=MovementType.ADJUSTMENT_IN, user=user)
        results, barrier = [], threading.Barrier(2)

        def move(source, destination):
            try:
                barrier.wait()
                create_transfer(user=user, from_warehouse=source, to_warehouse=destination,
                                transfer_date=timezone.localdate(),
                                items=[{"grade": grade, "quantity_kg": Decimal("10")}])
                results.append("ok")
            except Exception as exc:  # a deadlock would surface here
                results.append(type(exc).__name__)
            finally:
                connection.close()

        threads = [threading.Thread(target=move, args=(a, b)),
                   threading.Thread(target=move, args=(b, a))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(results, ["ok", "ok"])
        self.assertEqual(StockBalance.objects.get(warehouse=a, grade=grade).quantity_kg, Decimal("100"))
        self.assertEqual(StockBalance.objects.get(warehouse=b, grade=grade).quantity_kg, Decimal("100"))