from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import Opportunity, STAGE_DEFINITIONS, StageRecord


@receiver(post_save, sender=Opportunity)
def ensure_opportunity_stages(sender, instance, **kwargs):
    now = timezone.now()
    existing_sequences = set(
        instance.stages.filter(is_legacy=False).values_list(
            "sequence",
            flat=True,
        )
    )
    missing = []
    for sequence, key, name in STAGE_DEFINITIONS:
        if sequence in existing_sequences:
            continue
        if sequence < instance.current_stage:
            status = StageRecord.Status.COMPLETED
            reached_at = now
            completed_at = now
        elif sequence == instance.current_stage:
            status = StageRecord.Status.CURRENT
            reached_at = now
            completed_at = None
        else:
            status = StageRecord.Status.LOCKED
            reached_at = None
            completed_at = None
        missing.append(
            StageRecord(
                opportunity=instance,
                sequence=sequence,
                key=key,
                name=name,
                status=status,
                reached_at=reached_at,
                completed_at=completed_at,
            )
        )
    if missing:
        StageRecord.objects.bulk_create(missing)
