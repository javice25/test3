from django.core.exceptions import ValidationError
from django.db import models

from .base import (
    OrganizationScopedModel,
    normalize_code,
    normalize_text,
)
from .project import Project


class Phase(OrganizationScopedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="cost_control_phases",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="phases",
    )
    code = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    start_date = models.DateField(null=True, blank=True)
    target_end_date = models.DateField(null=True, blank=True)
    actual_end_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["project_id", "sort_order", "code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "code"],
                name="cc_phase_project_code_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=[
                    "organization",
                    "project",
                    "status",
                    "sort_order",
                ],
                name="cc_phase_org_project_idx",
            ),
        ]

    def _normalize_fields(self):
        self.code = normalize_code(self.code)
        self.name = normalize_text(self.name)
        self.status = normalize_text(self.status).lower()

    def clean(self):
        super().clean()
        if not self.organization_id or not self.project_id:
            return

        database_alias = self._database_alias()
        project_exists = (
            Project.objects.using(database_alias)
            .for_org(self.organization_id)
            .filter(pk=self.project_id)
            .exists()
        )
        if not project_exists:
            raise ValidationError(
                {
                    "project": (
                        "Phase project must belong to the same organization."
                    )
                }
            )

        if not self.pk:
            return
        original_project_id = (
            type(self)
            ._base_manager.using(database_alias)
            .filter(pk=self.pk)
            .values_list("project_id", flat=True)
            .first()
        )
        if (
            original_project_id is not None
            and self.project_id != original_project_id
        ):
            # Local import avoids the ProjectCostCode -> Phase model cycle.
            from .project_cost_code import ProjectCostCode

            has_assignments = (
                ProjectCostCode._base_manager.using(database_alias)
                .filter(phase_id=self.pk)
                .exists()
            )
            if has_assignments:
                raise ValidationError(
                    {
                        "project": (
                            "Phase project cannot change after a project "
                            "cost code is assigned to the phase."
                        )
                    }
                )

    def __str__(self):
        return f"{self.project}: {self.name}"
