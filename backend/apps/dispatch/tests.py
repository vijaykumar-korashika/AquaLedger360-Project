import threading
from decimal import Decimal

from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone

from apps.accounts.models import Role
from apps.catalog.models import DailyRate, ShrimpGrade
from apps.core.Execpetions import BusinessRuleError
from apps.inventory.models import MovementType, StockBalance, StockLedger, Warehouse
from apps.inventory.services import post_movement
from apps.parties.models import Customer
from apps.sales import services as sales_services
from apps.sales.models import SalesOrder
from apps.sales.tests import SalesBase, make_user
from apps.sales.tests import URL as SALES_URL
from . import services as dispatch_services
from .models import Vehicle

DSP = "/api/v1/dispatches/"
VEH = "/api/v1/vehicles/"


class DispatchBase(SalesBase):
    def setUp(self):
        super().setUp()
        self.customer.address, self.customer.city = "Plot 5, Fish Market", "Hyderabad"
        self.customer.save()
        self.vehicle = Vehicle.objects.create(
            registration_number="TS09AB1234", vehicle_type="refrigerated_truck",
            capacity_kg=Decimal("500"))

    def credit_customer(self):
        self.customer.credit_limit = Decimal("100000")
        self.customer.save()

    def pack(self, user, order_id, **over):
        data = {"order": order_id, "box_count": 2}
        data.update(over)
        self.client.force_authenticate(user)
        return self.client.post(DSP, data, format="json")

    def dact(self, user, dispatch_id, action, data=None):
        self.client.force_authenticate(user)
        return self.client.post(f"{DSP}{dispatch_id}/{action}/", data or {}, format="json")

    def ship(self, user, dispatch_id, **over):
        data = {"vehicle": str(self.vehicle.id), "driver_name": "Ramesh",
                "driver_phone": "9876501234"}
        data.update(over)
        return self.dact(user, dispatch_id, "dispatch", data)

    def packed(self, qty="10"):
        order_id = self.confirmed(qty)
        return order_id, self.pack(self.wh_mgr, order_id).data["id"]

    def order_status(self, order_id):
        self.client.force_authenticate(self.owner)
        return self.client.get(f"{SALES_URL}{order_id}/").data["status"]


class VehicleTests(DispatchBase):
    def create_vehicle(self, user, number):
        self.client.force_authenticate(user)
        return self.client.post(VEH, {"registration_number": number,
                                      "vehicle_type": "insulated_van",
                                      "capacity_kg": "300"}, format="json")

    def test_registration_is_normalised(self):
        res = self.create_vehicle(self.delivery, "ts 10 cd 5678")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["registration_number"], "TS10CD5678")

    def test_duplicate_after_normalising_rejected(self):
        self.assertEqual(self.create_vehicle(self.delivery, "ts09-ab-1234").status_code, 400)

    def test_invalid_number_rejected(self):
        self.assertEqual(self.create_vehicle(self.delivery, "12345").status_code, 400)

    def test_access_rules(self):
        self.assertEqual(self.create_vehicle(self.wh_mgr, "TS10CD5678").status_code, 403)
        self.client.force_authenticate(self.delivery)
        self.assertEqual(self.client.get(VEH).status_code, 200)


class PackingTests(DispatchBase):
    def test_pack_confirmed_order(self):
        oid = self.confirmed("10")
        res = self.pack(self.wh_mgr, oid)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["dispatch_number"], "DSP-0001")
        self.assertEqual(res.data["status"], "packed")
        self.assertEqual(res.data["delivery_address"], "Plot 5, Fish Market, Hyderabad")
        self.assertEqual(self.order_status(oid), "packed")
        self.assertEqual(self.balance().quantity_kg, Decimal("100"))   # stock has not left yet
        self.assertEqual(self.balance().reserved_kg, Decimal("10"))

    def test_cannot_pack_unconfirmed_order(self):
        self.assertEqual(self.pack(self.wh_mgr, self.order()).status_code, 400)

    def test_cannot_pack_twice(self):
        oid = self.confirmed("10")
        self.pack(self.wh_mgr, oid)
        self.assertEqual(self.pack(self.wh_mgr, oid).status_code, 400)

    def test_address_required(self):
        self.customer.address = self.customer.city = ""
        self.customer.save()
        oid = self.confirmed("10")
        self.assertEqual(self.pack(self.wh_mgr, oid).status_code, 400)
        self.assertEqual(self.pack(self.wh_mgr, oid, delivery_address="Shop 3, Market").status_code, 201)

    def test_box_count_must_be_positive(self):
        self.assertEqual(self.pack(self.wh_mgr, self.confirmed("10"), box_count=0).status_code, 400)

    def test_cancel_packing_returns_order_to_confirmed(self):
        oid, did = self.packed()
        res = self.dact(self.wh_mgr, did, "cancel", {"reason": "Wrong boxes"})
        self.assertEqual(res.data["status"], "cancelled")
        self.assertEqual(self.order_status(oid), "confirmed")
        self.assertEqual(self.balance().reserved_kg, Decimal("10"))    # still held
        again = self.pack(self.wh_mgr, oid)
        self.assertEqual(again.status_code, 201)
        self.assertEqual(again.data["dispatch_number"], "DSP-0002")

    def test_sales_order_cannot_be_cancelled_while_packed(self):
        oid, _ = self.packed()
        self.assertEqual(self.act(self.owner, oid, "cancel", {"reason": "x"}).status_code, 400)


class DispatchTests(DispatchBase):
    def test_dispatch_issues_stock_and_releases_reservation(self):
        self.credit_customer()
        oid, did = self.packed()
        res = self.ship(self.delivery, did)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "dispatched")
        self.assertEqual(res.data["vehicle_number"], "TS09AB1234")
        self.assertEqual(self.balance().quantity_kg, Decimal("90"))
        self.assertEqual(self.balance().reserved_kg, Decimal("0"))
        row = StockLedger.objects.filter(reference_id=oid).get()
        self.assertEqual(row.movement_type, MovementType.SALE_ISSUE)
        self.assertEqual(row.quantity_kg, Decimal("-10"))
        self.assertEqual(self.order_status(oid), "dispatched")

    def test_cash_customer_must_pay_before_dispatch(self):
        oid, did = self.packed()   # credit limit 0 = cash customer
        self.assertEqual(self.ship(self.delivery, did).status_code, 400)
        self.assertEqual(self.balance().quantity_kg, Decimal("100"))
        self.assertEqual(self.balance().reserved_kg, Decimal("10"))
        SalesOrder.objects.filter(pk=oid).update(amount_paid=Decimal("4000"))
        self.assertEqual(self.ship(self.delivery, did).status_code, 200)
        self.assertEqual(self.balance().quantity_kg, Decimal("90"))

    def test_payment_error_does_not_reveal_prices(self):
        _, did = self.packed()
        res = self.ship(self.delivery, did)
        self.assertNotIn("4000", str(res.data))

    def test_vehicle_capacity_enforced(self):
        self.credit_customer()
        _, did = self.packed()
        small = Vehicle.objects.create(registration_number="TS10CD5678",
                                       vehicle_type="insulated_van", capacity_kg=Decimal("5"))
        self.assertEqual(self.ship(self.delivery, did, vehicle=str(small.id)).status_code, 400)

    def test_inactive_vehicle_rejected(self):
        self.credit_customer()
        _, did = self.packed()
        self.vehicle.is_active = False
        self.vehicle.save()
        self.assertEqual(self.ship(self.delivery, did).status_code, 400)

    def test_driver_details_required(self):
        self.credit_customer()
        _, did = self.packed()
        self.assertEqual(self.ship(self.delivery, did, driver_name="").status_code, 400)
        self.assertEqual(self.ship(self.delivery, did, driver_phone="123").status_code, 400)

    def test_cannot_dispatch_twice(self):
        self.credit_customer()
        _, did = self.packed()
        self.assertEqual(self.ship(self.delivery, did).status_code, 200)
        self.assertEqual(self.ship(self.delivery, did).status_code, 400)
        self.assertEqual(self.balance().quantity_kg, Decimal("90"))

    def test_role_separation(self):
        self.credit_customer()
        oid = self.confirmed("10")
        self.assertEqual(self.pack(self.delivery, oid).status_code, 403)
        did = self.pack(self.wh_mgr, oid).data["id"]
        self.assertEqual(self.ship(self.wh_mgr, did).status_code, 403)


class DeliveryTests(DispatchBase):
    def test_deliver_records_receiver(self):
        self.credit_customer()
        oid, did = self.packed()
        self.ship(self.delivery, did)
        self.assertEqual(self.dact(self.delivery, did, "deliver", {}).status_code, 400)
        res = self.dact(self.delivery, did, "deliver", {"received_by_name": "Suresh"})
        self.assertEqual(res.data["status"], "delivered")
        self.assertEqual(res.data["received_by_name"], "Suresh")
        self.assertIsNotNone(res.data["delivered_at"])
        self.assertEqual(self.order_status(oid), "delivered")

    def test_cannot_deliver_before_dispatch(self):
        _, did = self.packed()
        res = self.dact(self.delivery, did, "deliver", {"received_by_name": "Suresh"})
        self.assertEqual(res.status_code, 400)

    def test_cannot_cancel_after_dispatch(self):
        self.credit_customer()
        _, did = self.packed()
        self.ship(self.delivery, did)
        self.assertEqual(self.dact(self.wh_mgr, did, "cancel", {"reason": "x"}).status_code, 400)

    def test_delivered_orders_still_count_as_credit_exposure(self):
        self.customer.credit_limit = Decimal("5000")
        self.customer.save()
        _, did = self.packed()        # 4000, unpaid
        self.ship(self.delivery, did)
        self.dact(self.delivery, did, "deliver", {"received_by_name": "Suresh"})
        second = self.order("5")      # 2000 -> 4000 + 2000 > 5000
        res = self.act(self.sales, second, "submit")
        self.assertEqual(res.data["status"], "pending_approval")


class DispatchVisibilityTests(DispatchBase):
    def test_delivery_view_has_no_prices(self):
        _, did = self.packed()
        self.client.force_authenticate(self.delivery)
        res = self.client.get(f"{DSP}{did}/")
        self.assertEqual(res.status_code, 200)
        forbidden = {"rate_per_kg", "list_rate", "amount", "total_amount", "amount_paid"}
        self.assertFalse(forbidden & set(res.data))
        for item in res.data["items"]:
            self.assertFalse(forbidden & set(item))
        self.assertEqual(res.data["total_kg"], Decimal("10"))

    def test_sales_can_view_but_not_pack_and_purchasing_cannot_view(self):
        oid, _ = self.packed()
        self.client.force_authenticate(self.sales)
        self.assertEqual(self.client.get(DSP).status_code, 200)
        self.assertEqual(self.pack(self.sales, oid).status_code, 403)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get(DSP).status_code, 403)


class DoubleDispatchTests(TransactionTestCase):
    def test_parallel_dispatch_issues_stock_once(self):
        owner = make_user("o@x.com", Role.OWNER)
        sales = make_user("s@x.com", Role.SALES_MANAGER)
        wh_mgr = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        delivery = make_user("d@x.com", Role.DELIVERY_MANAGER)
        customer = Customer.objects.create(
            name="Sea Foods", phone="9123456780", customer_type="wholesale",
            address="Plot 5", credit_limit=Decimal("100000"))
        grade = ShrimpGrade.objects.create(count_per_kg=30)
        wh = Warehouse.objects.create(name="Cold Store 1", warehouse_type="cold_storage")
        DailyRate.objects.create(grade=grade, rate_type="sell", rate_per_kg="400",
                                 effective_date=timezone.localdate(), set_by=owner)
        post_movement(warehouse=wh, grade=grade, quantity_kg=Decimal("100"),
                      movement_type=MovementType.ADJUSTMENT_IN, user=wh_mgr)
        order = sales_services.create_sales_order(
            user=sales, customer=customer,
            items=[{"grade": grade, "warehouse": wh, "quantity_kg": Decimal("10")}])
        sales_services.submit_order(order, sales)
        dispatch = dispatch_services.pack_order(user=wh_mgr, order=order, box_count=2)
        vehicle = Vehicle.objects.create(registration_number="TS09AB1234",
                                         vehicle_type="refrigerated_truck")
        results, barrier = [], threading.Barrier(2)

        def ship():
            try:
                barrier.wait()
                dispatch_services.ship_dispatch(dispatch, delivery, vehicle=vehicle,
                                                driver_name="Ramesh", driver_phone="9876501234")
                results.append("ok")
            except BusinessRuleError:
                results.append("rejected")
            finally:
                connection.close()

        threads = [threading.Thread(target=ship) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sorted(results), ["ok", "rejected"])
        balance = StockBalance.objects.get(warehouse=wh, grade=grade)
        self.assertEqual(balance.quantity_kg, Decimal("90"))
        self.assertEqual(balance.reserved_kg, Decimal("0"))