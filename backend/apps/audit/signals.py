from decimal import Decimal

from django.apps import apps as django_apps
from django.db import models
from django.db.models.signals import post_save, pre_save

from .context import get_actor, get_ip
from .models import AuditLog

# Business tables worth auditing. Stock and payment history have their own ledgers.
TRACKED = [
    "accounts.user", "parties.farmer", "parties.customer",
    "catalog.shrimpgrade", "catalog.dailyrate",
    "purchasing.purchaseorder", "inventory.warehouse", "inventory.goodsreceipt",
    "inventory.stocktransfer", "inventory.stockadjustment",
    "sales.salesorder", "dispatch.vehicle", "dispatch.dispatch",
    "finance.payment", "expenses.expensecategory", "expenses.expense",
]

IGNORED_FIELDS = {"id", "created_at", "updated_at", "password", "last_login"}


def _snapshot(instance):
    data = {}
    for field in instance._meta.concrete_fields:
        if field.name in IGNORED_FIELDS:
            continue
        value = field.value_from_object(instance)
        if value is None:
            data[field.name] = None
        elif isinstance(field, models.DecimalField):
            data[field.name] = format(Decimal(value), f".{field.decimal_places}f")
        else:
            data[field.name] = str(value)
    return data


def capture_old(sender, instance, raw=False, **kwargs):
    if raw or instance._state.adding:
        instance._audit_old = None
        return
    old = sender._default_manager.filter(pk=instance.pk).first()
    instance._audit_old = _snapshot(old) if old else None


def write_log(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    new = _snapshot(instance)
    if created:
        action = "create"
        changes = {k: [None, v] for k, v in new.items() if v is not None}
    else:
        old = getattr(instance, "_audit_old", None) or {}
        changes = {k: [old.get(k), v] for k, v in new.items() if old.get(k) != v}
        if not changes:
            return
        action = "update"
    actor = get_actor()
    AuditLog.objects.create(
        actor=actor, actor_email=actor.email if actor else "", action=action,
        entity_type=sender._meta.label_lower, entity_id=str(instance.pk),
        entity_label=str(instance)[:200], changes=changes, ip_address=get_ip())


def connect():
    for label in TRACKED:
        model = django_apps.get_model(label)
        pre_save.connect(capture_old, sender=model, dispatch_uid=f"audit_pre_{label}")
        post_save.connect(write_log, sender=model, dispatch_uid=f"audit_post_{label}")