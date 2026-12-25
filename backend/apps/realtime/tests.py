from decimal import Decimal
from unittest.mock import patch

from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.cache import cache
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.catalog.models import ShrimpGrade
from apps.dispatch.tests import DispatchBase
from apps.finance.tests import FinanceBase
from apps.inventory.models import MovementType, Warehouse
from apps.inventory.services import post_movement
from apps.notifications.services import notify
from apps.sales.models import SalesOrder
from apps.sales.tests import SalesBase
from .consumers import EventsConsumer
from .tickets import issue_ticket, redeem_ticket


def make_user(email, role):
    return User.objects.create_user(email, "pass12345", full_name=email, role=role)


def events(pub, name):
    return [c for c in pub.call_args_list if c.args[0] == name]


class EventWiringTests(SalesBase):
    def test_order_status_event_audience(self):
        with patch("apps.realtime.signals.publish") as pub:
            self.order()
        call = events(pub, "order.status")[0]
        self.assertEqual(call.args[1]["status"], "draft")
        self.assertEqual(set(call.kwargs["roles"]),
                         {Role.OWNER, Role.SALES_MANAGER, Role.ACCOUNTS_MANAGER})
        self.assertEqual(call.kwargs["user_ids"], [self.sales.id])

    def test_stock_event_audience_and_payload(self):
        with patch("apps.realtime.signals.publish") as pub:
            self.confirmed("10")
        call = events(pub, "stock.changed")[-1]
        self.assertEqual(call.args[1]["reserved_kg"], "10.00")
        self.assertEqual(call.args[1]["available_kg"], "90.00")
        roles = set(call.kwargs["roles"])
        self.assertEqual(roles, {Role.OWNER, Role.WAREHOUSE_MANAGER, Role.SALES_MANAGER,
                                 Role.ACCOUNTS_MANAGER})
        self.assertNotIn(Role.DELIVERY_MANAGER, roles)
        self.assertNotIn(Role.PURCHASE_MANAGER, roles)

    def test_no_event_when_status_did_not_change(self):
        oid = self.order()
        order = SalesOrder.objects.get(pk=oid)
        with patch("apps.realtime.signals.publish") as pub:
            order.notes = "just a note"
            order.save()
        self.assertEqual(events(pub, "order.status"), [])

    def test_first_movement_into_a_new_warehouse_emits_one_event(self):
        other = Warehouse.objects.create(name="Cold Store 2", warehouse_type="cold_storage")
        with patch("apps.realtime.signals.publish") as pub:
            post_movement(warehouse=other, grade=self.g30, quantity_kg=Decimal("10"),
                          movement_type=MovementType.ADJUSTMENT_IN, user=self.wh_mgr)
        calls = events(pub, "stock.changed")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[1]["quantity_kg"], "10.00")

class DispatchEventTests(DispatchBase):
    def test_dispatch_event_has_no_prices_and_reaches_delivery(self):
        self.credit_customer()
        with patch("apps.realtime.signals.publish") as pub:
            self.packed()
        call = events(pub, "dispatch.status")[0]
        self.assertEqual(set(call.args[1]), {"id", "number", "order_number", "status"})
        roles = set(call.kwargs["roles"])
        self.assertIn(Role.DELIVERY_MANAGER, roles)
        self.assertNotIn(Role.ACCOUNTS_MANAGER, roles)
        self.assertNotIn(Role.PURCHASE_MANAGER, roles)


class PaymentEventTests(FinanceBase):
    def test_payment_event_goes_only_to_finance_roles(self):
        oid = self.confirmed("10")
        with patch("apps.realtime.signals.publish") as pub:
            self.receipt(self.accounts, oid)
        call = events(pub, "payment.changed")[-1]
        self.assertEqual(call.args[1]["status"], "posted")
        self.assertEqual(set(call.kwargs["roles"]), {Role.OWNER, Role.ACCOUNTS_MANAGER})


class TicketTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("s@x.com", Role.SALES_MANAGER)

    def test_requires_login(self):
        self.assertEqual(self.client.post("/api/v1/realtime/ticket/").status_code, 401)

    def test_ticket_is_single_use(self):
        self.client.force_authenticate(self.user)
        res = self.client.post("/api/v1/realtime/ticket/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(redeem_ticket(res.data["ticket"]), str(self.user.id))
        self.assertIsNone(redeem_ticket(res.data["ticket"]))

    def test_unknown_or_empty_ticket_rejected(self):
        self.assertIsNone(redeem_ticket("nope"))
        self.assertIsNone(redeem_ticket(""))


class LiveEventTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.owner = make_user("o@x.com", Role.OWNER)
        self.wh_mgr = make_user("w@x.com", Role.WAREHOUSE_MANAGER)
        self.delivery = make_user("d@x.com", Role.DELIVERY_MANAGER)
        self.wh = Warehouse.objects.create(name="Cold Store 1", warehouse_type="cold_storage")
        self.grade = ShrimpGrade.objects.create(count_per_kg=30)

    def communicator(self, ticket):
        return WebsocketCommunicator(EventsConsumer.as_asgi(), f"/ws/events/?ticket={ticket}")

    async def open(self, user):
        comm = self.communicator(issue_ticket(user))
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        hello = await comm.receive_json_from()
        self.assertEqual(hello["event"], "connected")
        self.assertEqual(hello["data"]["role"], user.role)
        return comm

    def add_stock(self):
        post_movement(warehouse=self.wh, grade=self.grade, quantity_kg=Decimal("10"),
                      movement_type=MovementType.ADJUSTMENT_IN, user=self.wh_mgr)

    async def test_bad_and_reused_tickets_are_rejected(self):
        bad = self.communicator("not-a-ticket")
        connected, code = await bad.connect()
        self.assertFalse(connected)
        self.assertEqual(code, 4401)
        ticket = issue_ticket(self.owner)
        first = self.communicator(ticket)
        connected, _ = await first.connect()
        self.assertTrue(connected)
        second = self.communicator(ticket)
        connected, code = await second.connect()
        self.assertFalse(connected)
        await first.disconnect()

    async def test_stock_event_reaches_warehouse_but_not_delivery(self):
        warehouse = await self.open(self.wh_mgr)
        delivery = await self.open(self.delivery)
        try:
            await database_sync_to_async(self.add_stock)()
            event = await warehouse.receive_json_from(timeout=3)
            self.assertEqual(event["event"], "stock.changed")
            self.assertEqual(event["data"]["quantity_kg"], "10.00")
            self.assertTrue(await delivery.receive_nothing(timeout=0.5))
        finally:
            await warehouse.disconnect()
            await delivery.disconnect()

    async def test_notification_is_pushed_to_one_user_only(self):
        owner = await self.open(self.owner)
        warehouse = await self.open(self.wh_mgr)
        try:
            await database_sync_to_async(notify)(
                [self.owner], category="system", title="Hello", message="Only for you")
            event = await owner.receive_json_from(timeout=3)
            self.assertEqual(event["event"], "notification.new")
            self.assertEqual(event["data"]["title"], "Hello")
            self.assertTrue(await warehouse.receive_nothing(timeout=0.5))
        finally:
            await owner.disconnect()
            await warehouse.disconnect()

    async def test_ping_gets_pong(self):
        owner = await self.open(self.owner)
        try:
            await owner.send_json_to({"type": "ping"})
            self.assertEqual((await owner.receive_json_from())["event"], "pong")
        finally:
            await owner.disconnect()