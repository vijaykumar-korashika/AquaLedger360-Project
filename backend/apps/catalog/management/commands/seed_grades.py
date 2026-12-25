from django.core.management.base import BaseCommand
from apps.catalog.models import ShrimpGrade


class Command(BaseCommand):
    help = "Create the standard shrimp grades"

    def handle(self, *args, **opts):
        for count in (20, 30, 40, 50):
            _, created = ShrimpGrade.objects.get_or_create(
                count_per_kg=count, defaults={"label": f"{count} count"}
            )
            self.stdout.write(f"Count {count}: {'created' if created else 'exists'}")