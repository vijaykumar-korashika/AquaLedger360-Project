from django.db import transaction
from .models import SequenceCounter


def next_code(prefix: str, width: int = 4) -> str:
    with transaction.atomic():
        counter, _ = SequenceCounter.objects.select_for_update().get_or_create(key=prefix)
        counter.last_value += 1
        counter.save(update_fields=["last_value"])
        return f"{prefix}-{counter.last_value:0{width}d}"