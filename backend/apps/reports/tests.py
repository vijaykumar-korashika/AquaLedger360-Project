from datetime import timedelta
from decimal import Decimal

from apps.dispatch import services as dispatch_services
from apps.dispatch.models import Vehicle
from apps.expenses import services as expense_services
from apps.expenses.models import ExpenseCategory
from apps.finance.models import Payment
from apps.finance.tests import FinanceBase
from apps.sales.models import SalesOrder


class ReportsBase(FinanceBase):
    def setUp(self):
        super().setUp()   # purchase of 80 kg received at 300 = 24,000
        self.customer.credit_limit = Decimal("100000")
        self.customer.save()
        self.shipped_id = self.confirmed("10")                       # 4,000
        order = SalesOrder.objects.get(pk=self.shipped_id)
        dispatch = dispatch_services.pack_order(
            user=self.wh_mgr, order=order, box_count=1, delivery_address="Shop 3, Market")
        vehicle = Vehicle.objects.create(registration_number="TS09AB1234",
                                         vehicle_type="refrigerated_truck")
        dispatch = dispatch_services.ship_dispatch(
            dispatch, self.delivery, vehicle=vehicle, driver_name="Ramesh",
            driver_phone="9876501234")
        dispatch_services.deliver_dispatch(dispatch, self.delivery, received_by_name="Suresh")
        self.confirmed("5")                                          # 2,000, not shipped
        self.receipt(self.accounts, self.shipped_id, "1500")
        self.farmer_pay(self.accounts, "5000")
        self.category = ExpenseCategory.objects.create(name="Ice and packaging")
        expense_services.create_expense(
            user=self.accounts, category=self.category, amount=Decimal("1000"),
            expense_date=self.today, description="Ice blocks", mode="cash")

    def report(self, user, name, params=None):
        self.client.force_authenticate(user)
        return self.client.get(f"/api/v1/reports/{name}/", params or {})


class SummaryTests(ReportsBase):
    def test_summary_numbers(self):
        res = self.report(self.accounts, "summary")
        self.assertEqual(res.status_code, 200)
        d = res.data
        self.assertEqual(d["revenue"], Decimal("4000"))
        self.assertEqual(d["purchases"], Decimal("24000"))
        self.assertEqual(d["expenses"], Decimal("1000"))
        self.assertEqual(d["operating_result"], Decimal("-21000"))
        self.assertEqual(d["collections"], Decimal("1500"))
        self.assertEqual(d["payments_to_farmers"], Decimal("5000"))
        self.assertEqual(d["receivables"], Decimal("4500"))   # 4,000 + 2,000 - 1,500
        self.assertEqual(d["payables"], Decimal("19000"))     # 24,000 - 5,000
        self.assertIn("not accounting profit", d["operating_result_note"])

    def test_unapproved_expenses_are_not_counted(self):
        expense_services.create_expense(
            user=self.accounts, category=self.category, amount=Decimal("20000"),
            expense_date=self.today, description="Pending big spend", mode="cash")
        self.assertEqual(self.report(self.accounts, "summary").data["expenses"], Decimal("1000"))

    def test_reversed_receipt_leaves_collections(self):
        payment = Payment.objects.get(direction="receipt")
        self.pact(self.owner, payment.id, "reverse", {"reason": "Cheque bounced"})
        d = self.report(self.accounts, "summary").data
        self.assertEqual(d["collections"], Decimal("0"))
        self.assertEqual(d["receivables"], Decimal("6000"))

    def test_date_range_filters_period_figures(self):
        yesterday = str(self.today - timedelta(days=1))
        d = self.report(self.accounts, "summary", {"from": yesterday, "to": yesterday}).data
        self.assertEqual(d["revenue"], Decimal("0"))
        self.assertEqual(d["purchases"], Decimal("0"))
        self.assertEqual(d["expenses"], Decimal("0"))

    def test_stock_top_customers_and_grades(self):
        d = self.report(self.owner, "summary").data
        self.assertEqual(d["stock"], [{"grade_count": 30, "quantity_kg": Decimal("170"),
                                       "reserved_kg": Decimal("5"),
                                       "available_kg": Decimal("165")}])
        self.assertEqual(d["top_customers"][0]["name"], "Sea Foods")
        self.assertEqual(d["top_customers"][0]["total"], Decimal("4000"))
        self.assertEqual(d["sales_by_grade"],
                         [{"grade_count": 30, "kg": Decimal("10"), "value": Decimal("4000")}])


class TrendAndAccessTests(ReportsBase):
    def test_trend_has_one_row_per_day(self):
        three_days_ago = str(self.today - timedelta(days=2))
        rows = self.report(self.accounts, "trend",
                           {"from": three_days_ago, "to": str(self.today)}).data
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["revenue"], Decimal("0"))
        self.assertEqual(rows[2]["revenue"], Decimal("4000"))
        self.assertEqual(rows[2]["purchases"], Decimal("24000"))
        self.assertEqual(rows[2]["expenses"], Decimal("1000"))

    def test_invalid_ranges_rejected(self):
        today = self.today
        res = self.report(self.accounts, "summary",
                          {"from": str(today), "to": str(today - timedelta(days=1))})
        self.assertEqual(res.status_code, 400)
        res = self.report(self.accounts, "summary",
                          {"from": str(today - timedelta(days=400)), "to": str(today)})
        self.assertEqual(res.status_code, 400)
        res = self.report(self.accounts, "trend",
                          {"from": str(today - timedelta(days=100)), "to": str(today)})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.report(self.accounts, "summary", {"from": "not-a-date"}).status_code, 400)

    def test_access_control(self):
        for user in (self.sales, self.wh_mgr, self.delivery, self.buyer):
            self.assertEqual(self.report(user, "summary").status_code, 403)
        for user in (self.accounts, self.owner):
            self.assertEqual(self.report(user, "summary").status_code, 200)