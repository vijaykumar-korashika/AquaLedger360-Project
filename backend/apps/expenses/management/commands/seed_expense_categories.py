from django.core.management.base import BaseCommand

from apps.expenses.models import ExpenseCategory

CATEGORIES = ["Transport", "Fuel", "Ice and packaging", "Cold storage electricity",
              "Salaries", "Rent", "Maintenance", "Other"]


class Command(BaseCommand):
    help = "Create the standard expense categories"

    def handle(self, *args, **opts):
        for name in CATEGORIES:
            _, created = ExpenseCategory.objects.get_or_create(name=name)
            self.stdout.write(f"{name}: {'created' if created else 'exists'}")