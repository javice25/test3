from django.core.exceptions import ValidationError
from django.db import models

from cost_control.validators import (
    validate_currency_code,
    validate_iana_timezone,
)

from .base import (
    OrganizationScopedModel,
    normalize_code,
    normalize_text,
)
from .entity import Entity


class Project(OrganizationScopedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="cost_control_projects",
    )
    entity = models.ForeignKey(
        Entity,
        on_delete=models.PROTECT,
        related_name="projects",
    )
    code = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    project_type = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    currency = models.CharField(
        max_length=3,
        validators=[validate_currency_code],
    )
    timezone = models.CharField(
        max_length=64,
        validators=[validate_iana_timezone],
    )
    start_date = models.DateField(null=True, blank=True)
    target_completion_date = models.DateField(null=True, blank=True)
    external_id = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                name="cc_project_org_code_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "status", "code"],
                name="cc_project_org_status_idx",
            ),
            models.Index(
                fields=["organization", "entity", "status"],
                name="cc_project_org_entity_idx",
            ),
        ]

    def _normalize_fields(self):
        self.code = normalize_code(self.code)
        self.name = normalize_text(self.name)
        self.project_type = normalize_text(self.project_type)
        self.status = normalize_text(self.status).lower()
        self.currency = normalize_text(self.currency).upper()
        self.timezone = normalize_text(self.timezone)
        self.external_id = normalize_text(self.external_id)

    def clean(self):
        super().clean()
        if not self.organization_id or not self.entity_id:
            return

        database_alias = self._database_alias()
        entity_exists = (
            Entity.objects.using(database_alias)
            .for_org(self.organization_id)
            .filter(pk=self.entity_id)
            .exists()
        )
        if not entity_exists:
            raise ValidationError(
                {
                    "entity": (
                        "Project entity must belong to the same organization."
                    )
                }
            )

        if not self.pk:
            return
        original_currency = (
            type(self)
            ._base_manager.using(database_alias)
            .filter(pk=self.pk)
            .values_list("currency", flat=True)
            .first()
        )
        if (
            original_currency is not None
            and self.currency != original_currency
        ):
            # Local imports avoid financial-model -> Project cycles.
            from .budget import ProjectBudget
            from .commitment import ProjectCommitment

            has_financial_history = (
                ProjectBudget._base_manager.using(database_alias)
                .filter(project_id=self.pk)
                .exists()
                or ProjectCommitment._base_manager.using(database_alias)
                .filter(project_id=self.pk)
                .exists()
            )
            if has_financial_history:
                raise ValidationError(
                    {
                        "currency": (
                            "Project currency cannot change after financial "
                            "history has been created."
                        )
                    }
                )

    def __str__(self):
        return self.name
