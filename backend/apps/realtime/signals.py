from django.apps import apps as django_apps
from django.db.models.signals import post_save, pre_save

from apps.accounts.models import Role
from apps.notifications.services import notify_roles
from . import payloads
from .publisher import publish

STATUS_MODELS = {
    "sales.salesorder": {
        "event": "order.status", "payload": payloads.sales_order,
        "roles": [Role.OWNER, Role.SALES_MANAGER, Role.ACCOUNTS_MANAGER],
        "user_field": "created_by_id", "pending": "pending_approval",
        "title": "Sales order needs approval",
        "message": lambda o: f"{o.order_number} for {o.customer.name}: {o.approval_reason}",
    },
    "purchasing.purchaseorder": {
        "event": "purchase.status", "payload": payloads.purchase_order,
        "roles": [Role.OWNER, Role.PURCHASE_MANAGER, Role.WAREHOUSE_MANAGER,
                  Role.ACCOUNTS_MANAGER],
        "user_field": "created_by_id", "pending": "pending_approval",
        "title": "Purchase order needs approval",
        "message": lambda o: f"{o.po_number} for {o.farmer.name} totals {o.total_amount}.",
    },
    "dispatch.dispatch": {
        "event": "dispatch.status", "payload": payloads.dispatch,
        "roles": [Role.OWNER, Role.WAREHOUSE_MANAGER, Role.DELIVERY_MANAGER,
                  Role.SALES_MANAGER],
        "pending": None,
    },
    "finance.payment": {
        "event": "payment.changed", "payload": payloads.payment,
        "roles": [Role.OWNER, Role.ACCOUNTS_MANAGER],
        "user_field": "recorded_by_id", "pending": "pending_approval",
        "title": "Payment needs approval",
        "message": lambda p: f"{p.payment_number}: {p.amount} to {p.farmer.name}.",
    },
    "inventory.stockadjustment": {
        "event": None, "pending": "pending",
        "title": "Stock adjustment needs approval",
        "message": lambda a: (f"{a.adjustment_number}: {a.get_direction_display().lower()} of "
                              f"{a.quantity_kg} kg ({a.get_reason_display().lower()}) "
                              f"in {a.warehouse.name}."),
    },
    "expenses.expense": {
        "event": None, "pending": "pending_approval",
        "title": "Expense needs approval",
        "message": lambda e: f"{e.expense_number}: {e.amount} for {e.description}.",
    },
}

STOCK_ROLES = [Role.OWNER, Role.WAREHOUSE_MANAGER, Role.SALES_MANAGER, Role.ACCOUNTS_MANAGER]


def capture_status(sender, instance, raw=False, **kwargs):
    if raw or instance._state.adding:
        instance._rt_old_status = None
        return
    instance._rt_old_status = (sender._default_manager.filter(pk=instance.pk)
                               .values_list("status", flat=True).first())


def on_status_saved(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    if not created and getattr(instance, "_rt_old_status", None) == instance.status:
        return   # saved for some other reason: nothing to announce
    config = STATUS_MODELS[sender._meta.label_lower]
    if config["event"]:
        owner_field = config.get("user_field")
        user_ids = [getattr(instance, owner_field)] if owner_field else []
        publish(config["event"], config["payload"](instance), roles=config["roles"],
                user_ids=[u for u in user_ids if u])
    if instance.status == config["pending"]:
        notify_roles([Role.OWNER], category="approval", title=config["title"],
                     message=config["message"](instance),
                     entity_type=sender._meta.label_lower, entity_id=str(instance.pk))


def on_stock_saved(sender, instance, created, raw=False, **kwargs):
    if raw or created:
        return   # a brand-new zero row is just bookkeeping; the real change is saved right after
    publish("stock.changed", payloads.stock_balance(instance), roles=STOCK_ROLES)

def connect():
    for label in STATUS_MODELS:
        model = django_apps.get_model(label)
        pre_save.connect(capture_status, sender=model, dispatch_uid=f"rt_pre_{label}")
        post_save.connect(on_status_saved, sender=model, dispatch_uid=f"rt_post_{label}")
    post_save.connect(on_stock_saved, sender=django_apps.get_model("inventory.stockbalance"),
                      dispatch_uid="rt_stock")