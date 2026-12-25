from datetime import timedelta
from decimal import Decimal

from celery import shared_task
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import Role
from apps.catalog.models import ShrimpGrade
from apps.finance.services import customer_dues
from apps.inventory.models import StockBalance
from apps.reports import services as report_services
from .models import Notification, NotificationCategory as C
from .services import notify_roles


def _start_of_today():
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


@shared_task(name="apps.notifications.tasks.check_low_stock")
def check_low_stock():
    """Alert when a grade's available stock (on hand minus reserved) is below its reorder level."""
    since = timezone.now() - timedelta(hours=24)
    totals = {r["grade_id"]: r for r in (
        StockBalance.objects.values("grade_id").order_by()
        .annotate(on_hand=Sum("quantity_kg"), reserved=Sum("reserved_kg")))}
    alerted = 0
    for grade in ShrimpGrade.objects.filter(is_active=True, reorder_level_kg__gt=0):
        row = totals.get(grade.id)
        available = (row["on_hand"] - row["reserved"]) if row else Decimal("0")
        if available >= grade.reorder_level_kg:
            continue
        if Notification.objects.filter(category=C.LOW_STOCK, entity_id=str(grade.id),
                                       created_at__gte=since).exists():
            continue   # at most one alert per grade per day
        notify_roles([Role.OWNER, Role.WAREHOUSE_MANAGER], category=C.LOW_STOCK,
                     title=f"Low stock: count {grade.count_per_kg}",
                     message=(f"Available stock is {available} kg, below the reorder level "
                              f"of {grade.reorder_level_kg} kg."),
                     entity_type="catalog.shrimpgrade", entity_id=str(grade.id))
        alerted += 1
    return alerted


@shared_task(name="apps.notifications.tasks.check_customers_over_limit")
def check_customers_over_limit():
    over = [row for row in customer_dues() if row["over_limit"]]
    if not over:
        return 0
    if Notification.objects.filter(category=C.CREDIT,
                                   created_at__gte=_start_of_today()).exists():
        return 0
    names = ", ".join(row["name"] for row in over[:5])
    more = f" and {len(over) - 5} more" if len(over) > 5 else ""
    notify_roles([Role.OWNER, Role.ACCOUNTS_MANAGER], category=C.CREDIT,
                 title=f"{len(over)} customer(s) over their credit limit",
                 message=f"Over the limit: {names}{more}.")
    return len(over)


@shared_task(name="apps.notifications.tasks.daily_business_summary")
def daily_business_summary():
    if Notification.objects.filter(category=C.SUMMARY,
                                   created_at__gte=_start_of_today()).exists():
        return 0
    today = timezone.localdate()
    d = report_services.summary(today, today)
    message = (f"Revenue {d['revenue']}, purchases {d['purchases']}, expenses {d['expenses']}. "
               f"Collections {d['collections']}. Receivables {d['receivables']}, "
               f"payables {d['payables']}.")
    return len(notify_roles([Role.OWNER], category=C.SUMMARY,
                            title=f"Daily summary for {today:%d %b %Y}", message=message))


@shared_task(name="apps.notifications.tasks.cleanup_old_notifications")
def cleanup_old_notifications():
    cutoff = timezone.now() - timedelta(days=90)
    deleted, _ = Notification.objects.filter(is_read=True, created_at__lt=cutoff).delete()
    return deleted