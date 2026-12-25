import threading
from decimal import Decimal

from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from apps.accounts.models import Role
from apps.catalog.models import DailyRate, ShrimpGrade
from apps.core.Execpetions import BusinessRuleError
from apps.dispatch import services as dispatch_services
from apps.dispatch.models import Vehicle
from apps.inventory import services as inventory_services
from apps.inventory.models import MovementType, Warehouse
from apps.inventory.services import post_movement
from apps.parties.models import Customer, Farmer
from apps.purchasing import services as po_services
from apps.purchasing.models import PurchaseOrder
from apps.sales import services as sales_services
from apps.sales.models import SalesOrder
from apps.sales.tests import SalesBase, make_user
from . import services as finance_services

PAY = "/api/v1/payments/"
DUES = "/api/v1/dues/"


class FinanceBase(SalesBase):
    def setUp(self):
        super().setUp()
        self.farmer = Farmer.objects.create(name="Ravi", phone="9876543210", village="Bhimavaram")
        po = po_services.create_purchase_order(
            user=self.buyer, farmer=self.farmer, purchase_date=self.today,
            items=[{"grade": self.g30, "quantity_kg": Decimal("100"), "rate_per_kg": Decimal("300")}])
        self.po = po_services.submit_order(po, self.buyer)   # 30,000: auto-approved
        self.grn = inventory_services.receive_goods(         # 80 kg received -> 24,000 payable
            user=self.wh_mgr, purchase_order=self.po, warehouse=self.wh,
            received_date=self.today,
            items=[{"grade": self.g30, "received_kg": Decimal("80"), "rejected_kg": Decimal("0")}])

    def receipt(self, user, order_id, amount="4000", **over):
        data = {"customer": str(self.customer.id), "amount": amount, "mode": "cash",
                "payment_date": str(self.today),
                "allocations": [{"order": str(order_id), "amount": amount}]}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(PAY, data, format="json")

    def farmer_pay(self, user, amount="24000", **over):
        data = {"farmer": str(self.farmer.id), "amount": amount, "mode": "bank_transfer",
                "reference_no": "UTR123", "payment_date": str(self.today),
                "allocations": [{"order": str(self.po.id), "amount": amount}]}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(PAY, data, format="json")

    def pact(self, user, payment_id, action, data=None):
        self.client.force_authenticate(user)
        return self.client.post(f"{PAY}{payment_id}/{action}/", data or {}, format="json")

    def paid(self, order_id):
        return SalesOrder.objects.get(pk=order_id).amount_paid

    def po_paid(self):
        return PurchaseOrder.objects.get(pk=self.po.pk).amount_paid


class CustomerReceiptTests(FinanceBase):
    def test_receipt_updates_order_paid(self):
        oid = self.confirmed("10")  # 4,000
        res = self.receipt(self.accounts, oid)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["payment_number"], "RCT-0001")
        self.assertEqual(res.data["status"], "posted")
        self.assertEqual(res.data["applied_to"][0]["order_number"], "SO-0001")
        self.assertEqual(self.paid(oid), Decimal("4000"))

    def test_partial_payments_accumulate_and_cannot_overpay(self):
        oid = self.confirmed("10")
        self.assertEqual(self.receipt(self.accounts, oid, "1500").status_code, 201)
        self.assertEqual(self.receipt(self.accounts, oid, "2500").status_code, 201)
        self.assertEqual(self.receipt(self.accounts, oid, "1").status_code, 400)
        self.assertEqual(self.paid(oid), Decimal("4000"))

    def test_overpayment_rejected_and_changes_nothing(self):
        oid = self.confirmed("10")
        self.assertEqual(self.receipt(self.accounts, oid, "5000").status_code, 400)
        self.assertEqual(self.paid(oid), Decimal("0"))

    def test_payment_unlocks_dispatch_for_cash_customer(self):
        oid = self.confirmed("10")
        dispatch = dispatch_services.pack_order(
            user=self.wh_mgr, order=SalesOrder.objects.get(pk=oid), box_count=1,
            delivery_address="Shop 3, Market")
        vehicle = Vehicle.objects.create(registration_number="TS09AB1234",
                                         vehicle_type="refrigerated_truck")
        ship = dict(vehicle=vehicle, driver_name="Ramesh", driver_phone="9876501234")
        with self.assertRaises(BusinessRuleError):
            dispatch_services.ship_dispatch(dispatch, self.delivery, **ship)
        self.assertEqual(self.receipt(self.accounts, oid).status_code, 201)
        shipped = dispatch_services.ship_dispatch(dispatch, self.delivery, **ship)
        self.assertEqual(shipped.status, "dispatched")

    def test_allocations_must_add_up_to_amount(self):
        oid = self.confirmed("10")
        res = self.receipt(self.accounts, oid, "4000",
                           allocations=[{"order": str(oid), "amount": "3000"}])
        self.assertEqual(res.status_code, 400)

    def test_non_cash_needs_reference(self):
        oid = self.confirmed("10")
        self.assertEqual(self.receipt(self.accounts, oid, mode="upi").status_code, 400)
        self.assertEqual(self.receipt(self.accounts, oid, mode="upi",
                                      reference_no="UPI998877").status_code, 201)

    def test_other_customers_order_rejected(self):
        other = Customer.objects.create(name="Other", phone="9000000001", customer_type="retail")
        order = sales_services.create_sales_order(
            user=self.sales, customer=other,
            items=[{"grade": self.g30, "warehouse": self.wh, "quantity_kg": Decimal("5")}])
        sales_services.submit_order(order, self.sales)
        self.assertEqual(self.receipt(self.accounts, order.id, "2000").status_code, 400)

    def test_draft_order_is_not_payable(self):
        self.assertEqual(self.receipt(self.accounts, self.order("10")).status_code, 400)

    def test_duplicate_orders_and_future_date_rejected(self):
        oid = self.confirmed("10")
        dup = [{"order": str(oid), "amount": "2000"}, {"order": str(oid), "amount": "2000"}]
        self.assertEqual(self.receipt(self.accounts, oid, allocations=dup).status_code, 400)
        self.assertEqual(self.receipt(self.accounts, oid,
                                      payment_date="2999-01-01").status_code, 400)

    def test_exactly_one_party_required(self):
        oid = self.confirmed("10")
        both = self.receipt(self.accounts, oid, farmer=str(self.farmer.id))
        self.assertEqual(both.status_code, 400)
        neither = self.receipt(self.accounts, oid, customer=None)
        self.assertEqual(neither.status_code, 400)


class ReversalTests(FinanceBase):
    def test_reversal_restores_outstanding(self):
        oid = self.confirmed("10")
        pid = self.receipt(self.accounts, oid).data["id"]
        res = self.pact(self.owner, pid, "reverse", {"reason": "Cheque bounced"})
        self.assertEqual(res.data["status"], "reversed")
        self.assertEqual(self.paid(oid), Decimal("0"))
        self.assertEqual(self.pact(self.owner, pid, "reverse", {"reason": "again"}).status_code, 400)

    def test_reversal_needs_owner_and_reason(self):
        pid = self.receipt(self.accounts, self.confirmed("10")).data["id"]
        self.assertEqual(self.pact(self.accounts, pid, "reverse", {"reason": "x"}).status_code, 403)
        self.assertEqual(self.pact(self.owner, pid, "reverse", {}).status_code, 400)

    def test_order_with_payments_cannot_be_cancelled(self):
        oid = self.confirmed("10")
        pid = self.receipt(self.accounts, oid).data["id"]
        self.assertEqual(self.act(self.owner, oid, "cancel", {"reason": "x"}).status_code, 400)
        self.pact(self.owner, pid, "reverse", {"reason": "Wrong order"})
        res = self.act(self.owner, oid, "cancel", {"reason": "Customer withdrew"})
        self.assertEqual(res.data["status"], "cancelled")


class FarmerPaymentTests(FinanceBase):
    def test_payment_limited_to_value_received(self):
        res = self.farmer_pay(self.accounts, "24000")      # 80 kg x 300
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["payment_number"], "PAY-0001")
        self.assertEqual(self.po_paid(), Decimal("24000"))
        self.assertEqual(self.farmer_pay(self.accounts, "1").status_code, 400)

    def test_cannot_pay_for_goods_not_yet_received(self):
        # 100 kg were ordered (30,000) but only 80 kg (24,000) arrived
        self.assertEqual(self.farmer_pay(self.accounts, "25000").status_code, 400)
        self.assertEqual(self.po_paid(), Decimal("0"))

    @override_settings(FARMER_PAYMENT_APPROVAL_LIMIT=Decimal("10000"))
    def test_large_payment_waits_for_owner_approval(self):
        res = self.farmer_pay(self.accounts, "20000")
        self.assertEqual(res.data["status"], "pending_approval")
        self.assertEqual(self.po_paid(), Decimal("0"))
        pid = res.data["id"]
        self.assertEqual(self.pact(self.accounts, pid, "approve").status_code, 403)
        done = self.pact(self.owner, pid, "approve")
        self.assertEqual(done.data["status"], "posted")
        self.assertEqual(self.po_paid(), Decimal("20000"))

    @override_settings(FARMER_PAYMENT_APPROVAL_LIMIT=Decimal("10000"))
    def test_rejected_payment_changes_nothing(self):
        pid = self.farmer_pay(self.accounts, "20000").data["id"]
        self.assertEqual(self.pact(self.owner, pid, "reject", {}).status_code, 400)
        res = self.pact(self.owner, pid, "reject", {"reason": "Verify weights first"})
        self.assertEqual(res.data["status"], "rejected")
        self.assertEqual(self.po_paid(), Decimal("0"))

    def test_receipt_cannot_be_cancelled_after_payment(self):
        self.farmer_pay(self.accounts, "1000")
        self.client.force_authenticate(self.wh_mgr)
        res = self.client.post(f"/api/v1/goods-receipts/{self.grn.id}/cancel/",
                               {"reason": "x"}, format="json")
        self.assertEqual(res.status_code, 400)


class FinanceAccessAndDuesTests(FinanceBase):
    def test_access_control(self):
        oid = self.confirmed("10")
        self.assertEqual(self.receipt(self.wh_mgr, oid).status_code, 403)
        self.assertEqual(self.receipt(self.sales, oid).status_code, 403)
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(PAY).status_code, 403)
        self.assertEqual(self.client.get(f"{DUES}customers/").status_code, 403)
        self.client.force_authenticate(self.accounts)
        self.assertEqual(self.client.get(PAY).status_code, 200)

    def test_customer_dues(self):
        oid = self.confirmed("10")
        self.receipt(self.accounts, oid, "1000")
        self.client.force_authenticate(self.accounts)
        rows = self.client.get(f"{DUES}customers/").data
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["outstanding"], Decimal("3000"))
        self.assertFalse(rows[0]["over_limit"])
        self.receipt(self.accounts, oid, "3000")
        self.assertEqual(self.client.get(f"{DUES}customers/").data, [])

    def test_farmer_dues(self):
        self.farmer_pay(self.accounts, "5000")
        self.client.force_authenticate(self.accounts)
        row = self.client.get(f"{DUES}farmers/").data[0]
        self.assertEqual(row["payable"], Decimal("24000"))
        self.assertEqual(row["balance"], Decimal("19000"))


class ParallelPaymentTests(TransactionTestCase):
    def test_simultaneous_receipts_cannot_overpay_an_order(self):
        owner = make_user("o@x.com", Role.OWNER)
        sales = make_user("s@x.com", Role.SALES_MANAGER)
        wh_mgr = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        accounts = make_user("a@x.com", Role.ACCOUNTS_MANAGER)
        customer = Customer.objects.create(name="Sea Foods", phone="9123456780",
                                           customer_type="wholesale")
        grade = ShrimpGrade.objects.create(count_per_kg=30)
        wh = Warehouse.objects.create(name="Cold Store 1", warehouse_type="cold_storage")
        DailyRate.objects.create(grade=grade, rate_type="sell", rate_per_kg="400",
                                 effective_date=timezone.localdate(), set_by=owner)
        post_movement(warehouse=wh, grade=grade, quantity_kg=Decimal("100"),
                      movement_type=MovementType.ADJUSTMENT_IN, user=wh_mgr)
        order = sales_services.create_sales_order(
            user=sales, customer=customer,
            items=[{"grade": grade, "warehouse": wh, "quantity_kg": Decimal("10")}])  # 4,000
        sales_services.submit_order(order, sales)
        results, barrier = [], threading.Barrier(2)

        def pay():
            try:
                barrier.wait()
                finance_services.record_payment(
                    user=accounts, customer=customer, amount=Decimal("3000"), mode="cash",
                    payment_date=timezone.localdate(),
                    allocations=[{"order": order.id, "amount": Decimal("3000")}])
                results.append("ok")
            except BusinessRuleError:
                results.append("rejected")
            finally:
                connection.close()

        threads = [threading.Thread(target=pay) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sorted(results), ["ok", "rejected"])
        self.assertEqual(SalesOrder.objects.get(pk=order.id).amount_paid, Decimal("3000"))