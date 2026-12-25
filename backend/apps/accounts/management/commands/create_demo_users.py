from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Role, User

DEMO_USERS = [
    ("owner@aqualedger.com", "Business Owner", Role.OWNER),
    ("purchase@aqualedger.com", "Purchase Manager", Role.PURCHASE_MANAGER),
    ("warehouse@aqualedger.com", "Warehouse Manager", Role.WAREHOUSE_MANAGER),
    ("sales@aqualedger.com", "Sales Manager", Role.SALES_MANAGER),
    ("accounts@aqualedger.com", "Accounts Manager", Role.ACCOUNTS_MANAGER),
    ("delivery@aqualedger.com", "Delivery Manager", Role.DELIVERY_MANAGER),
]


class Command(BaseCommand):
    help = "Create one demo user per working role (development only)"

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True)

    def handle(self, *args, password, **options):
        if not settings.DEBUG:
            raise CommandError("Demo users can only be created when DEBUG=True.")
        for email, name, role in DEMO_USERS:
            user, created = User.objects.get_or_create(
                email=email, defaults={"full_name": name, "role": role})
            if created:
                user.set_password(password)
                user.save()
            self.stdout.write(f"{email}: {'created' if created else 'already exists'} ({role})")