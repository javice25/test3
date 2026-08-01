from django.core.exceptions import ValidationError
from django.db import transaction


def _inactive_value(instance):
    status_class = getattr(type(instance), "Status", None)
    return getattr(status_class, "INACTIVE", "inactive")


@transaction.atomic
def save_foundation_record(instance):
    """Validate cross-table business rules before persisting a record."""

    if instance.pk and instance.organization_id:
        database_alias = instance._database_alias()
        (
            type(instance)
            .objects.using(database_alias)
            .for_org(instance.organization_id)
            .select_for_update()
            .only("pk")
            .filter(pk=instance.pk)
            .first()
        )
    instance.full_clean()
    instance.save()
    return instance


@transaction.atomic
def save_cost_code_record(instance):
    """Serialize one tenant's hierarchy before its final cycle validation."""

    list(
        type(instance)
        .objects.for_org(instance.organization_id)
        .select_for_update()
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    instance.full_clean()
    instance.save()
    return instance


@transaction.atomic
def deactivate_foundation_record(instance):
    """Soft-deactivate a foundation record without cascading or deleting."""

    if hasattr(instance, "is_active"):
        if not instance.is_active:
            return instance
        instance.is_active = False
        update_fields = ["is_active", "updated_at"]
    else:
        inactive = _inactive_value(instance)
        if instance.status == inactive:
            return instance
        instance.status = inactive
        update_fields = ["status", "updated_at"]
    instance.full_clean()
    instance.save(update_fields=update_fields)
    return instance


def validation_message_dict(error):
    if isinstance(error, ValidationError):
        if hasattr(error, "message_dict"):
            return error.message_dict
        return {"detail": error.messages}
    return {"detail": "The record could not be saved."}
