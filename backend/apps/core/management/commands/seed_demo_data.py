from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.catalog.models import DailyRate, ShrimpGrade
from apps.dispatch import services as dispatch_services
from apps.dispatch.models import Vehicle
from apps.expenses import services as expense_services
from apps.expenses.models import ExpenseCategory
from apps.finance import services as finance_services
from apps.inventory import services as inventory_services
from apps.inventory.models import Warehouse
from apps.parties.models import Customer, Farmer
from apps.purchasing import services as po_services
from apps.sales import services as sales_services

D = Decimal

STAFF = [
    ("owner", "owner@aqualedger.com", "Business Owner", Role.OWNER),
    ("buyer", "purchase@aqualedger.com", "Purchase Manager", Role.PURCHASE_MANAGER),
    ("warehouse", "warehouse@aqualedger.com", "Warehouse Manager", Role.WAREHOUSE_MANAGER),
    ("sales", "sales@aqualedger.com", "Sales Manager", Role.SALES_MANAGER),
    ("accounts", "accounts@aqualedger.com", "Accounts Manager", Role.ACCOUNTS_MANAGER),
    ("delivery", "delivery@aqualedger.com", "Delivery Manager", Role.DELIVERY_MANAGER),
]
RATES = [(20, 520, 585), (30, 430, 485), (40, 370, 415), (50, 320, 360)]  # count, buy, sell per kg
FARMERS = [
    ("Ravi Teja", "9848011001", "Bhimavaram"), ("Srinivas Reddy", "9848011002", "Nellore"),
    ("Lakshmi Prasad", "9848011003", "Kakinada"), ("Venkat Rao", "9848011004", "Narsapur"),
]
CUSTOMERS = [  # name, phone, type, city, address, credit limit, GSTIN
    ("Sea Harvest Traders", "9000100001", "wholesale", "Hyderabad", "Plot 12, Bowenpally Market", 500000, "36AABCS1234F1Z5"),
    ("Coastal Exports", "9000100002", "wholesale", "Visakhapatnam", "Gate 4, Fishing Harbour", 300000, "37AABCC5678G1Z2"),
    ("Blue Wave Seafoods", "9000100003", "wholesale", "Chennai", "Kasimedu Market, Stall 18", 200000, ""),
    ("Fresh Catch Market", "9000100004", "retail", "Hyderabad", "Shop 7, Mehdipatnam", 0, ""),
    ("Hotel Bay View", "9000100005", "retail", "Hyderabad", "Banjara Hills, Road 3", 50000, ""),
]
CATEGORIES = ["Transport", "Fuel", "Ice and packaging", "Cold storage electricity",
              "Salaries", "Rent", "Maintenance", "Other"]


class Command(BaseCommand):
    help = "Fill the database with realistic demo data (development only)"

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Password for every demo user")

    @transaction.atomic   # if anything fails, nothing is kept
    def handle(self, *args, password, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data can only be created when DEBUG=True.")
        if Farmer.objects.exists() or Customer.objects.exists():
            raise CommandError("The database already has farmers or customers. Nothing was added.")
        today = timezone.localdate()

        # ---- people
        users = {}
        for key, email, name, role in STAFF:
            user, created = User.objects.get_or_create(
                email=email, defaults={"full_name": name, "role": role})
            if created:
                user.set_password(password)
                user.save()
            users[key] = user
        owner, buyer, wh_mgr = users["owner"], users["buyer"], users["warehouse"]
        sales, accounts, delivery = users["sales"], users["accounts"], users["delivery"]

        # ---- master data
        grades = {}
        for count, buy, sell in RATES:
            grade, _ = ShrimpGrade.objects.get_or_create(
                count_per_kg=count, defaults={"label": f"{count} count", "reorder_level_kg": D("100")})
            grades[count] = grade
            for rate_type, value in (("purchase", buy), ("sell", sell)):
                DailyRate.objects.get_or_create(
                    grade=grade, rate_type=rate_type, effective_date=today,
                    defaults={"rate_per_kg": D(value), "set_by": owner})
        cold, _ = Warehouse.objects.get_or_create(name="Cold Store 1", defaults={"warehouse_type": "cold_storage"})
        main, _ = Warehouse.objects.get_or_create(name="Main Warehouse", defaults={"warehouse_type": "warehouse"})
        farmers = [Farmer.objects.create(name=n, phone=p, village=v, address=f"{v}, Andhra Pradesh")
                   for n, p, v in FARMERS]
        sea, coastal, bluewave, fresh, hotel = [
            Customer.objects.create(name=n, phone=p, customer_type=t, city=c, address=a,
                                    credit_limit=D(limit), gst_number=g)
            for n, p, t, c, a, limit, g in CUSTOMERS]
        vehicle = Vehicle.objects.create(registration_number="TS09AB1234",
                                         vehicle_type="refrigerated_truck", capacity_kg=D("1500"))
        categories = {n: ExpenseCategory.objects.get_or_create(name=n)[0] for n in CATEGORIES}

        # ---- purchasing and receiving
        def purchase(farmer, lines, submit=True):
            order = po_services.create_purchase_order(
                user=buyer, farmer=farmer, purchase_date=today,
                items=[{"grade": grades[c], "quantity_kg": D(q), "rate_per_kg": D(r)} for c, q, r in lines])
            return po_services.submit_order(order, buyer) if submit else order

        def receive(order, warehouse, lines, batch):
            return inventory_services.receive_goods(
                user=wh_mgr, purchase_order=order, warehouse=warehouse, received_date=today, batch_no=batch,
                items=[{"grade": grades[c], "received_kg": D(r), "rejected_kg": D(x)} for c, r, x in lines])

        po1 = purchase(farmers[0], [(30, 300, 430), (40, 200, 370)])     # 2,03,000: needs the Owner
        po_services.approve_order(po1, owner)
        po2 = purchase(farmers[1], [(20, 100, 520), (50, 120, 320)])     # 90,400: auto-approved
        purchase(farmers[2], [(30, 400, 430)])                           # 1,72,000: left pending
        purchase(farmers[3], [(40, 50, 370)], submit=False)              # a draft
        receive(po1, cold, [(30, 300, 5), (40, 200, 0)], "BATCH-001")
        receive(po2, main, [(20, 100, 0), (50, 100, 0)], "BATCH-002")    # 20 kg of count 50 still due

        pay = finance_services.record_payment(
            user=accounts, farmer=farmers[0], amount=D("100000"), mode="bank_transfer",
            reference_no="UTR202612230001", payment_date=today,
            allocations=[{"order": po1.id, "amount": D("100000")}])
        if pay.status == "pending_approval":
            finance_services.approve_payment(pay, owner)
        finance_services.record_payment(
            user=accounts, farmer=farmers[1], amount=D("30000"), mode="upi",
            reference_no="UPI20261223", payment_date=today,
            allocations=[{"order": po2.id, "amount": D("30000")}])

        # ---- stock operations
        inventory_services.create_transfer(
            user=wh_mgr, from_warehouse=cold, to_warehouse=main, transfer_date=today,
            items=[{"grade": grades[40], "quantity_kg": D("20")}])
        inventory_services.create_adjustment(
            user=wh_mgr, warehouse=cold, grade=grades[30], direction="out", reason="spoilage",
            quantity_kg=D("5"), remark="Power cut, ice melted overnight")

        # ---- sales and dispatch
        def sell(customer, lines):
            items = []
            for count, kg, warehouse, rate in lines:
                item = {"grade": grades[count], "warehouse": warehouse, "quantity_kg": D(kg)}
                if rate:
                    item["rate_per_kg"] = D(rate)
                items.append(item)
            return sales_services.create_sales_order(user=sales, customer=customer, items=items)

        def move(order, stage):
            dispatch = dispatch_services.pack_order(
                user=wh_mgr, order=order, box_count=10, delivery_address=order.customer.address)
            if stage == "packed":
                return
            dispatch = dispatch_services.ship_dispatch(
                dispatch, delivery, vehicle=vehicle, driver_name="Ramesh", driver_phone="9876501234")
            if stage == "delivered":
                dispatch_services.deliver_dispatch(dispatch, delivery, received_by_name="Suresh")

        so1 = sales_services.submit_order(sell(sea, [(30, 100, cold, None)]), sales)
        move(so1, "delivered")
        finance_services.record_payment(
            user=accounts, customer=sea, amount=D("20000"), mode="upi", reference_no="UPI88123456",
            payment_date=today, allocations=[{"order": so1.id, "amount": D("20000")}])
        move(sales_services.submit_order(sell(coastal, [(40, 80, cold, None)]), sales), "packed")
        sales_services.submit_order(sell(bluewave, [(20, 50, main, 540)]), sales)    # big discount: Owner must approve
        sales_services.submit_order(sell(fresh, [(50, 30, main, None)]), sales)      # cash customer, unpaid
        sell(hotel, [(30, 10, cold, None)])                                          # a draft
        move(sales_services.submit_order(sell(sea, [(20, 40, main, None)]), sales), "dispatched")

        # ---- expenses
        def spend(category, amount, text, mode, ref=""):
            expense_services.create_expense(
                user=accounts, category=categories[category], amount=D(amount), expense_date=today,
                description=text, mode=mode, reference_no=ref)

        spend("Transport", 4500, "Lorry hire, Bhimavaram to Hyderabad", "cash")
        spend("Ice and packaging", 8200, "Ice blocks and thermocol boxes", "upi", "UPI55667788")
        spend("Cold storage electricity", 18000, "Power bill, December", "bank_transfer", "UTR202612230044")

        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write("Sign in with any of these (password = the one you chose):")
        for _, email, name, _ in STAFF:
            self.stdout.write(f"  {email}  ({name})")