from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate

from apps.core.money import money
from apps.dispatch.models import Dispatch, DispatchStatus
from apps.expenses.models import Expense, ExpenseStatus
from apps.finance.models import Payment, PaymentDirection, PaymentStatus
from apps.finance.services import customer_dues, farmer_dues
from apps.inventory.models import GoodsReceiptItem, ReceiptStatus, StockBalance
from apps.purchasing.models import PurchaseItem
from apps.sales.models import SalesItem

ZERO = Decimal("0")
SHIPPED = [DispatchStatus.DISPATCHED, DispatchStatus.DELIVERED]
NOTE = ("Revenue (dispatched orders) minus goods received minus approved expenses. "
        "This is not accounting profit: it ignores stock still on hand.")


def _shipped(start, end):
    return Dispatch.objects.filter(status__in=SHIPPED,
                                   dispatched_at__date__range=(start, end))


def _purchase_lines(start, end):
    """(received_date, amount) per order and grade: accepted kg x the order's rate."""
    rows = list(GoodsReceiptItem.objects
                .filter(receipt__status=ReceiptStatus.POSTED,
                        receipt__received_date__range=(start, end))
                .values("receipt__received_date", "receipt__purchase_order_id", "grade_id")
                .order_by().annotate(kg=Sum("accepted_kg")))
    order_ids = {r["receipt__purchase_order_id"] for r in rows}
    rates = {(i.order_id, i.grade_id): i.rate_per_kg
             for i in PurchaseItem.objects.filter(order_id__in=order_ids)}
    return [(r["receipt__received_date"],
             money(r["kg"] * rates[(r["receipt__purchase_order_id"], r["grade_id"])]))
            for r in rows]


def _expenses(start, end):
    return Expense.objects.filter(status=ExpenseStatus.APPROVED,
                                  expense_date__range=(start, end))


def _payments_total(direction, start, end):
    return (Payment.objects.filter(direction=direction, status=PaymentStatus.POSTED,
                                   payment_date__range=(start, end))
            .aggregate(t=Sum("amount"))["t"] or ZERO)


def summary(start, end):
    revenue = _shipped(start, end).aggregate(t=Sum("order__total_amount"))["t"] or ZERO
    purchases = sum((amount for _, amount in _purchase_lines(start, end)), ZERO)
    expenses = _expenses(start, end).aggregate(t=Sum("amount"))["t"] or ZERO
    customers, farmers = customer_dues(), farmer_dues()

    stock = [{"grade_count": r["grade__count_per_kg"], "quantity_kg": r["on_hand"],
              "reserved_kg": r["reserved"], "available_kg": r["on_hand"] - r["reserved"]}
             for r in (StockBalance.objects.values("grade__count_per_kg").order_by()
                       .annotate(on_hand=Sum("quantity_kg"), reserved=Sum("reserved_kg"))
                       .order_by("grade__count_per_kg"))]

    top_customers = [{"code": r["order__customer__code"], "name": r["order__customer__name"],
                      "total": r["total"], "orders": r["orders"]}
                     for r in (_shipped(start, end)
                               .values("order__customer__code", "order__customer__name")
                               .order_by()
                               .annotate(total=Sum("order__total_amount"),
                                         orders=Count("order", distinct=True))
                               .order_by("-total")[:5])]

    sales_by_grade = [{"grade_count": r["grade__count_per_kg"], "kg": r["kg"], "value": r["value"]}
                      for r in (SalesItem.objects
                                .filter(order__dispatches__status__in=SHIPPED,
                                        order__dispatches__dispatched_at__date__range=(start, end))
                                .values("grade__count_per_kg").order_by()
                                .annotate(kg=Sum("quantity_kg"), value=Sum("amount"))
                                .order_by("grade__count_per_kg"))]

    return {
        "period": {"from": start, "to": end},
        "revenue": revenue,
        "purchases": purchases,
        "expenses": expenses,
        "operating_result": revenue - purchases - expenses,
        "operating_result_note": NOTE,
        "collections": _payments_total(PaymentDirection.RECEIPT, start, end),
        "payments_to_farmers": _payments_total(PaymentDirection.PAYMENT, start, end),
        "receivables": sum((r["outstanding"] for r in customers), ZERO),
        "customers_over_limit": sum(1 for r in customers if r["over_limit"]),
        "payables": sum((r["balance"] for r in farmers), ZERO),
        "stock": stock,
        "top_customers": top_customers,
        "sales_by_grade": sales_by_grade,
    }


def trend(start, end):
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    rows = {d: {"date": d, "revenue": ZERO, "purchases": ZERO, "expenses": ZERO} for d in days}

    for r in (_shipped(start, end).annotate(day=TruncDate("dispatched_at"))
              .values("day").order_by().annotate(total=Sum("order__total_amount"))):
        rows[r["day"]]["revenue"] = r["total"]
    for day, amount in _purchase_lines(start, end):
        rows[day]["purchases"] += amount
    for r in (_expenses(start, end).values("expense_date").order_by()
              .annotate(total=Sum("amount"))):
        rows[r["expense_date"]]["expenses"] = r["total"]
    return [rows[d] for d in days]