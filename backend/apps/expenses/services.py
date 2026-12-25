from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.permissions import ensure_creator_or_owner, user_permissions
from apps.core.Execpetions import BusinessRuleError
from apps.core.sequences import next_code
from .models import Expense, ExpenseStatus

S = ExpenseStatus


@transaction.atomic
def create_expense(*, user, category, amount, expense_date, description, mode, reference_no=""):
    if not category.is_active:
        raise BusinessRuleError("This expense category is inactive.")
    auto = amount <= Decimal(settings.EXPENSE_APPROVAL_LIMIT)
    return Expense.objects.create(
        expense_number=next_code("EXP"), category=category, amount=amount,
        expense_date=expense_date, description=description, mode=mode,
        reference_no=reference_no.strip(), created_by=user,
        status=S.APPROVED if auto else S.PENDING_APPROVAL, auto_approved=auto,
        approved_at=timezone.now() if auto else None)


def _lock(expense):
    return Expense.objects.select_for_update().get(pk=expense.pk)


@transaction.atomic
def approve_expense(expense, user):
    expense = _lock(expense)
    if expense.status != S.PENDING_APPROVAL:
        raise BusinessRuleError("Only expenses pending approval can be approved.")
    expense.status = S.APPROVED
    expense.approved_by, expense.approved_at = user, timezone.now()
    expense.save()
    return expense


@transaction.atomic
def reject_expense(expense, user, reason):
    expense = _lock(expense)
    if expense.status != S.PENDING_APPROVAL:
        raise BusinessRuleError("Only expenses pending approval can be rejected.")
    expense.status = S.REJECTED
    expense.status_reason = reason
    expense.approved_by, expense.approved_at = user, timezone.now()
    expense.save()
    return expense


@transaction.atomic
def cancel_expense(expense, user, reason):
    expense = _lock(expense)
    if expense.status == S.PENDING_APPROVAL:
        ensure_creator_or_owner(expense, user)
    elif expense.status == S.APPROVED:
        if "expense.approve" not in user_permissions(user):
            raise PermissionDenied("Only an approver can cancel an approved expense.")
    else:
        raise BusinessRuleError("This expense can no longer be cancelled.")
    expense.status = S.CANCELLED
    expense.status_reason = reason
    expense.save()
    return expense