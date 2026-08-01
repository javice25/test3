import uuid

from django.core.exceptions import ValidationError
from django.db import models, router


class OrganizationScopedQuerySet(models.QuerySet):
    def for_org(self, organization):
        organization_id = getattr(organization, "pk", organization)
        if not organization_id:
            raise ValueError(
                "An organization is required for tenant-scoped queries."
            )
        return self.filter(organization_id=organization_id)


class OrganizationScopedManager(
    models.Manager.from_queryset(OrganizationScopedQuerySet)
):
    pass


class OrganizationScopedModel(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = OrganizationScopedManager()

    class Meta:
        abstract = True

    def _database_alias(self):
        return self._state.db or router.db_for_write(
            type(self),
            instance=self,
        )

    def _normalize_fields(self):
        """Normalize persisted identifiers before model validation."""

    def full_clean(
        self,
        exclude=None,
        validate_unique=True,
        validate_constraints=True,
    ):
        self._normalize_fields()
        return super().full_clean(
            exclude=exclude,
            validate_unique=validate_unique,
            validate_constraints=validate_constraints,
        )

    def clean(self):
        super().clean()
        if not self.pk:
            return

        original_organization_id = (
            type(self)
            ._base_manager.using(self._database_alias())
            .filter(pk=self.pk)
            .values_list("organization_id", flat=True)
            .first()
        )
        if (
            original_organization_id is not None
            and original_organization_id != self.organization_id
        ):
            raise ValidationError(
                {
                    "organization": (
                        "A cost-control record cannot be moved to another "
                        "organization."
                    )
                }
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


def normalize_code(value):
    return (value or "").strip().upper()


def normalize_text(value):
    return (value or "").strip()
