from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from cost_control.models import Phase


@transaction.atomic
def reorder_phases(*, organization, project, ordered_phase_ids):
    phases = list(
        Phase.objects.for_org(organization)
        .select_for_update()
        .filter(
            project=project,
            project__organization=organization,
        )
        .order_by("id")
    )
    existing = {phase.pk: phase for phase in phases}
    requested = list(ordered_phase_ids)
    if len(requested) != len(set(requested)):
        raise ValidationError(
            {"ordered_phase_ids": "Each phase may appear only once."}
        )
    if set(requested) != set(existing):
        raise ValidationError(
            {
                "ordered_phase_ids": (
                    "Provide every phase in the selected project exactly once."
                )
            }
        )

    changed = []
    updated_at = timezone.now()
    for position, phase_id in enumerate(requested, start=1):
        phase = existing[phase_id]
        desired_order = position * 10
        if phase.sort_order != desired_order:
            phase.sort_order = desired_order
            phase.updated_at = updated_at
            changed.append(phase)
    if changed:
        Phase.objects.bulk_update(
            changed,
            ["sort_order", "updated_at"],
        )
    return [existing[phase_id] for phase_id in requested]
