from django.core.exceptions import ValidationError
from django.db import models

from .base import OrganizationScopedModel, normalize_text
from .cost_code import CostCode
from .phase import Phase
from .project import Project


class ProjectCostCode(OrganizationScopedModel):
    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="project_cost_codes",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="project_cost_codes",
    )
    phase = models.ForeignKey(
        Phase,
        on_delete=models.PROTECT,
        related_name="project_cost_codes",
    )
    cost_code = models.ForeignKey(
        CostCode,
        on_delete=models.PROTECT,
        related_name="project_assignments",
    )
    project_alias = models.CharField(max_length=255, blank=True)
    description_override = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["project_id", "phase_id", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "phase", "cost_code"],
                name="cc_pcc_project_phase_code_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=[
                    "organization",
                    "project",
                    "phase",
                    "is_active",
                    "sort_order",
                ],
                name="cc_pcc_org_project_phase_idx",
            ),
            models.Index(
                fields=["organization", "cost_code", "is_active"],
                name="cc_pcc_org_costcode_idx",
            ),
        ]

    def _normalize_fields(self):
        self.project_alias = normalize_text(self.project_alias)

    def clean(self):
        super().clean()
        if not self.organization_id:
            return

        database_alias = self._database_alias()
        errors = {}

        if self.project_id:
            project_exists = (
                Project.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(pk=self.project_id)
                .exists()
            )
            if not project_exists:
                errors["project"] = (
                    "Project must belong to the same organization."
                )

        if self.phase_id:
            phase = (
                Phase.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(pk=self.phase_id)
                .values("project_id")
                .first()
            )
            if phase is None:
                errors["phase"] = (
                    "Phase must belong to the same organization."
                )
            elif self.project_id and phase["project_id"] != self.project_id:
                errors["phase"] = (
                    "Phase must belong to the selected project."
                )

        if self.cost_code_id:
            cost_code_exists = (
                CostCode.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(pk=self.cost_code_id)
                .exists()
            )
            if not cost_code_exists:
                errors["cost_code"] = (
                    "Cost code must belong to the same organization."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.project} / {self.phase}: "
            f"{self.project_alias or self.cost_code}"
        )
