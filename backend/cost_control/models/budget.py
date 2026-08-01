from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from cost_control.validators import (
    validate_currency_code,
    validate_nonnegative_finite_decimal,
)

from .base import OrganizationScopedModel, normalize_text
from .project import Project
from .project_cost_code import ProjectCostCode


class ProjectBudget(OrganizationScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="project_budgets",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="budgets",
    )
    name = models.CharField(max_length=255)
    version_number = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    currency = models.CharField(
        max_length=3,
        validators=[validate_currency_code],
    )
    notes = models.TextField(blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    activated_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="activated_project_budgets",
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="archived_project_budgets",
    )

    class Meta:
        ordering = ["project_id", "-version_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "version_number"],
                name="cc_budget_project_version_uniq",
            ),
            models.UniqueConstraint(
                fields=["project"],
                condition=models.Q(status="active"),
                name="cc_budget_one_active_project",
            ),
            models.CheckConstraint(
                condition=models.Q(version_number__gte=1),
                name="cc_budget_version_positive",
            ),
        ]
        indexes = [
            models.Index(
                fields=[
                    "organization",
                    "project",
                    "status",
                    "-version_number",
                ],
                name="cc_budget_org_project_status",
            ),
        ]

    def _normalize_fields(self):
        self.name = normalize_text(self.name)
        self.status = normalize_text(self.status).lower()
        self.currency = normalize_text(self.currency).upper()

    def clean(self):
        super().clean()
        errors = {}
        database_alias = self._database_alias()

        project = None
        if self.organization_id and self.project_id:
            project = (
                Project.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(pk=self.project_id)
                .only("id", "currency")
                .first()
            )
            if project is None:
                errors["project"] = (
                    "Budget project must belong to the same organization."
                )
            elif self.currency and self.currency != project.currency:
                errors["currency"] = (
                    "Budget currency must match the project currency."
                )

        if self.pk:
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
                errors["project"] = (
                    "A project budget cannot be moved to another project."
                )

        if not self.name:
            errors["name"] = "Budget name is required."
        if self.version_number is not None and self.version_number < 1:
            errors["version_number"] = (
                "Budget version number must be greater than zero."
            )

        activated_pair = bool(self.activated_at) == bool(self.activated_by_id)
        archived_pair = bool(self.archived_at) == bool(self.archived_by_id)
        if not activated_pair:
            errors["activated_at"] = (
                "Budget activation requires both an actor and timestamp."
            )
        if not archived_pair:
            errors["archived_at"] = (
                "Budget archiving requires both an actor and timestamp."
            )

        if self.status == self.Status.DRAFT:
            if self.activated_at or self.activated_by_id:
                errors["status"] = "Draft budgets cannot be activated."
            if self.archived_at or self.archived_by_id:
                errors["status"] = "Draft budgets cannot be archived."
        elif self.status == self.Status.ACTIVE:
            if not self.activated_at or not self.activated_by_id:
                errors["status"] = (
                    "Active budgets require activation details."
                )
            if self.archived_at or self.archived_by_id:
                errors["status"] = "Active budgets cannot be archived."
        elif self.status == self.Status.ARCHIVED:
            if not self.activated_at or not self.activated_by_id:
                errors["status"] = (
                    "Archived budgets must have prior activation details."
                )
            if not self.archived_at or not self.archived_by_id:
                errors["status"] = (
                    "Archived budgets require archiving details."
                )

        for field_name in ("activated_by", "archived_by"):
            actor_id = getattr(self, f"{field_name}_id")
            if not actor_id or not self.organization_id:
                continue
            actor_matches = (
                self._meta.get_field(field_name)
                .remote_field.model.objects.using(database_alias)
                .filter(
                    pk=actor_id,
                    membership__organization_id=self.organization_id,
                )
                .exists()
            )
            if not actor_matches:
                errors[field_name] = (
                    "Budget lifecycle actor must belong to the organization."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.project}: {self.name} v{self.version_number}"


class BudgetLine(OrganizationScopedModel):
    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="budget_lines",
    )
    budget = models.ForeignKey(
        ProjectBudget,
        on_delete=models.PROTECT,
        related_name="lines",
    )
    project_cost_code = models.ForeignKey(
        ProjectCostCode,
        on_delete=models.PROTECT,
        related_name="budget_lines",
    )
    original_amount = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        validators=[validate_nonnegative_finite_decimal],
    )
    forecast_to_complete = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[validate_nonnegative_finite_decimal],
    )
    notes = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["budget_id", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["budget", "project_cost_code"],
                name="cc_bline_budget_pcc_uniq",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(original_amount__gte=Decimal("0.00"))
                    & models.Q(
                        original_amount__lte=Decimal(
                            "999999999999999999.99"
                        )
                    )
                ),
                name="cc_bline_original_gte_zero",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(forecast_to_complete__isnull=True)
                    | (
                        models.Q(
                            forecast_to_complete__gte=Decimal("0.00")
                        )
                        & models.Q(
                            forecast_to_complete__lte=Decimal(
                                "999999999999999999.99"
                            )
                        )
                    )
                ),
                name="cc_bline_forecast_gte_zero",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "budget", "is_active", "sort_order"],
                name="cc_bline_org_budget_active",
            ),
            models.Index(
                fields=["organization", "project_cost_code", "is_active"],
                name="cc_bline_org_pcc_active",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.organization_id:
            return

        database_alias = self._database_alias()
        errors = {}
        budget = None
        assignment = None

        if self.budget_id:
            budget = (
                ProjectBudget.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(
                    pk=self.budget_id,
                    project__organization_id=self.organization_id,
                )
                .only("id", "project_id", "status")
                .first()
            )
            if budget is None:
                errors["budget"] = (
                    "Budget must belong to the same organization."
                )

        if self.project_cost_code_id:
            assignment = (
                ProjectCostCode.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(
                    pk=self.project_cost_code_id,
                    project__organization_id=self.organization_id,
                    phase__organization_id=self.organization_id,
                    cost_code__organization_id=self.organization_id,
                )
                .only("id", "project_id", "phase__project_id")
                .first()
            )
            if assignment is None:
                errors["project_cost_code"] = (
                    "Project cost code must belong to the same organization."
                )
            elif assignment.phase.project_id != assignment.project_id:
                errors["project_cost_code"] = (
                    "Project cost code must belong to one valid project graph."
                )

        if budget and assignment and budget.project_id != assignment.project_id:
            errors["project_cost_code"] = (
                "Project cost code must belong to the budget project."
            )

        original = None
        if self.pk:
            original = (
                type(self)
                ._base_manager.using(database_alias)
                .filter(pk=self.pk)
                .values(
                    "budget_id",
                    "project_cost_code_id",
                    "original_amount",
                    "forecast_to_complete",
                    "notes",
                    "sort_order",
                    "is_active",
                )
                .first()
            )
        if original is None and budget and budget.status != ProjectBudget.Status.DRAFT:
            errors["budget"] = (
                "New budget lines can only be added to a draft budget."
            )
        elif original is not None and budget:
            if self.budget_id != original["budget_id"]:
                errors["budget"] = (
                    "A budget line cannot be moved to another budget."
                )
            if (
                self.project_cost_code_id
                != original["project_cost_code_id"]
            ):
                errors["project_cost_code"] = (
                    "A budget line cannot change its project cost code."
                )
            if (
                budget.status != ProjectBudget.Status.DRAFT
                and self.original_amount != original["original_amount"]
            ):
                errors["original_amount"] = (
                    "Original amounts are immutable after budget activation."
                )
            if budget.status == ProjectBudget.Status.ARCHIVED:
                mutable_fields = (
                    "budget_id",
                    "project_cost_code_id",
                    "forecast_to_complete",
                    "notes",
                    "sort_order",
                    "is_active",
                )
                if any(
                    getattr(self, field_name) != original[field_name]
                    for field_name in mutable_fields
                ):
                    errors["budget"] = "Archived budgets are read-only."
            if (
                budget.status == ProjectBudget.Status.ACTIVE
                and not self.is_active
                and original["is_active"]
            ):
                errors["is_active"] = (
                    "Active budget lines cannot be deactivated."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.budget}: {self.project_cost_code}"
