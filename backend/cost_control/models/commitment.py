from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Sum

from cost_control.validators import (
    validate_currency_code,
    validate_nonnegative_finite_decimal,
)

from .base import (
    OrganizationScopedModel,
    OrganizationScopedQuerySet,
    normalize_code,
    normalize_text,
)
from .project import Project
from .project_cost_code import ProjectCostCode
from .vendor import Vendor, _actor_belongs_to_organization


ZERO_MONEY = Decimal("0.00")
MAX_MONEY = Decimal("999999999999999999.99")
MONEY_QUANTUM = Decimal("0.01")
MAX_QUANTITY = Decimal("9999999999999999.9999")
MAX_UNIT_COST = Decimal("9999999999999999.9999")


class FinancialHistoryQuerySet(OrganizationScopedQuerySet):
    def delete(self):
        raise ValidationError(
            "Bulk deletion of commitment financial history is not allowed."
        )


class FinancialHistoryManager(
    models.Manager.from_queryset(FinancialHistoryQuerySet)
):
    pass


class ProjectCommitment(OrganizationScopedModel):
    class Type(models.TextChoices):
        PRIME_CONTRACT = "prime_contract", "Prime Contract"
        SUBCONTRACT = "subcontract", "Subcontract"
        PURCHASE_ORDER = "purchase_order", "Purchase Order"
        PROFESSIONAL_SERVICES = (
            "professional_services",
            "Professional Services",
        )
        CONSULTANT_AGREEMENT = (
            "consultant_agreement",
            "Consultant Agreement",
        )
        UTILITY_AGREEMENT = "utility_agreement", "Utility Agreement"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        EXECUTED = "executed", "Executed"
        VOID = "void", "Void"

    objects = FinancialHistoryManager()

    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="project_commitments",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="commitments",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.PROTECT,
        related_name="commitments",
    )
    commitment_number = models.CharField(max_length=64)
    title = models.CharField(max_length=255)
    commitment_type = models.CharField(max_length=32, choices=Type.choices)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    description = models.TextField(blank=True)
    executed_date = models.DateField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    completion_date = models.DateField(null=True, blank=True)
    original_amount = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        default=ZERO_MONEY,
        validators=[validate_nonnegative_finite_decimal],
    )
    current_amount = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        default=ZERO_MONEY,
        validators=[validate_nonnegative_finite_decimal],
    )
    currency = models.CharField(
        max_length=3,
        validators=[validate_currency_code],
    )
    retention_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=ZERO_MONEY,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
    )
    payment_terms = models.CharField(max_length=255, blank=True)
    external_reference = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    void_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="created_project_commitments",
    )
    updated_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="updated_project_commitments",
    )
    executed_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="executed_project_commitments",
    )
    voided_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="voided_project_commitments",
    )
    executed_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["project_id", "commitment_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "commitment_number"],
                name="cc_commit_project_num_uniq",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(original_amount__gte=ZERO_MONEY)
                    & models.Q(original_amount__lte=MAX_MONEY)
                ),
                name="cc_commit_original_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(current_amount__gte=ZERO_MONEY)
                    & models.Q(current_amount__lte=MAX_MONEY)
                ),
                name="cc_commit_current_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(retention_percent__gte=Decimal("0.00"))
                    & models.Q(retention_percent__lte=Decimal("100.00"))
                ),
                name="cc_commit_retention_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status="draft",
                        original_amount=ZERO_MONEY,
                        executed_by__isnull=True,
                        executed_at__isnull=True,
                        voided_by__isnull=True,
                        voided_at__isnull=True,
                        void_reason="",
                    )
                    | models.Q(
                        status="executed",
                        executed_by__isnull=False,
                        executed_at__isnull=False,
                        voided_by__isnull=True,
                        voided_at__isnull=True,
                        void_reason="",
                    )
                    | models.Q(
                        status="void",
                        executed_by__isnull=False,
                        executed_at__isnull=False,
                        voided_by__isnull=False,
                        voided_at__isnull=False,
                    )
                    & ~models.Q(void_reason="")
                ),
                name="cc_commit_lifecycle_valid",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "project", "status", "-updated_at"],
                name="cc_commit_org_project",
            ),
            models.Index(
                fields=["organization", "vendor", "status"],
                name="cc_commit_org_vendor",
            ),
        ]

    def _normalize_fields(self):
        self.commitment_number = normalize_code(self.commitment_number)
        self.title = normalize_text(self.title)
        self.commitment_type = normalize_text(self.commitment_type).lower()
        self.status = normalize_text(self.status).lower()
        self.currency = normalize_text(self.currency).upper()
        self.payment_terms = normalize_text(self.payment_terms)
        self.external_reference = normalize_text(self.external_reference)
        self.void_reason = normalize_text(self.void_reason)

    def _active_line_total(self):
        if not self.pk:
            return ZERO_MONEY
        total = (
            CommitmentLine.objects.using(self._database_alias())
            .filter(
                organization_id=self.organization_id,
                commitment_id=self.pk,
                is_active=True,
            )
            .aggregate(total=Sum("amount"))["total"]
        )
        return (total or ZERO_MONEY).quantize(MONEY_QUANTUM)

    def clean(self):
        super().clean()
        errors = {}
        database_alias = self._database_alias()
        project = None
        vendor = None
        if not self.commitment_number:
            errors["commitment_number"] = "Commitment number is required."
        if not self.title:
            errors["title"] = "Commitment title is required."
        if self.organization_id and self.project_id:
            project = (
                Project.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(
                    pk=self.project_id,
                    entity__organization_id=self.organization_id,
                )
                .only("id", "currency")
                .first()
            )
            if project is None:
                errors["project"] = (
                    "Project must belong to the same organization."
                )
            elif self.currency and self.currency != project.currency:
                errors["currency"] = (
                    "Commitment currency must match the project currency."
                )
        if self.organization_id and self.vendor_id:
            vendor = (
                Vendor.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(pk=self.vendor_id)
                .only("id", "is_active")
                .first()
            )
            if vendor is None:
                errors["vendor"] = (
                    "Vendor must belong to the same organization."
                )

        original = None
        if self.pk:
            original = (
                type(self)
                ._base_manager.using(database_alias)
                .filter(pk=self.pk)
                .values(
                    "project_id",
                    "vendor_id",
                    "commitment_number",
                    "title",
                    "commitment_type",
                    "status",
                    "description",
                    "executed_date",
                    "start_date",
                    "completion_date",
                    "original_amount",
                    "current_amount",
                    "currency",
                    "retention_percent",
                    "payment_terms",
                    "external_reference",
                    "notes",
                    "void_reason",
                    "executed_by_id",
                    "voided_by_id",
                    "executed_at",
                    "voided_at",
                )
                .first()
            )
        if original is None:
            if self.status != self.Status.DRAFT:
                errors["status"] = "New commitments must be drafts."
            if vendor is not None and not vendor.is_active:
                errors["vendor"] = "Select an active vendor."
        else:
            if self.project_id != original["project_id"]:
                errors["project"] = (
                    "A commitment cannot be moved to another project."
                )
            allowed_transitions = {
                self.Status.DRAFT: {self.Status.DRAFT, self.Status.EXECUTED},
                self.Status.EXECUTED: {
                    self.Status.EXECUTED,
                    self.Status.VOID,
                },
                self.Status.VOID: {self.Status.VOID},
            }
            if self.status not in allowed_transitions.get(
                original["status"], set()
            ):
                errors["status"] = "This commitment status transition is invalid."
            if (
                self.status == self.Status.EXECUTED
                and original["status"] == self.Status.DRAFT
                and vendor is not None
                and not vendor.is_active
            ):
                errors["vendor"] = (
                    "An active vendor is required to execute a commitment."
                )
            if original["status"] != self.Status.DRAFT:
                immutable_fields = (
                    "project_id",
                    "vendor_id",
                    "commitment_number",
                    "title",
                    "commitment_type",
                    "description",
                    "executed_date",
                    "start_date",
                    "completion_date",
                    "original_amount",
                    "current_amount",
                    "currency",
                    "retention_percent",
                    "payment_terms",
                    "external_reference",
                    "notes",
                    "executed_by_id",
                    "executed_at",
                )
                if any(
                    getattr(self, field_name) != original[field_name]
                    for field_name in immutable_fields
                ):
                    errors["status"] = (
                        "Executed and voided commitments are immutable."
                    )
            if original["status"] == self.Status.VOID:
                void_history_fields = (
                    "status",
                    "void_reason",
                    "voided_by_id",
                    "voided_at",
                )
                if any(
                    getattr(self, field_name) != original[field_name]
                    for field_name in void_history_fields
                ):
                    errors["status"] = "Voided commitments are immutable."

        if self.start_date and self.completion_date:
            if self.completion_date < self.start_date:
                errors["completion_date"] = (
                    "Completion date cannot be before the start date."
                )
        executed_pair = bool(self.executed_by_id) == bool(self.executed_at)
        voided_pair = bool(self.voided_by_id) == bool(self.voided_at)
        if not executed_pair:
            errors["executed_at"] = (
                "Execution requires both an actor and timestamp."
            )
        if not voided_pair:
            errors["voided_at"] = "Void requires both an actor and timestamp."
        if self.status == self.Status.DRAFT:
            if self.original_amount != ZERO_MONEY:
                errors["original_amount"] = (
                    "Draft commitments cannot have an original amount."
                )
            if any(
                (
                    self.executed_by_id,
                    self.executed_at,
                    self.voided_by_id,
                    self.voided_at,
                    self.void_reason,
                )
            ):
                errors["status"] = (
                    "Draft commitments cannot have lifecycle history."
                )
        elif self.status == self.Status.EXECUTED:
            if not self.executed_by_id or not self.executed_at:
                errors["status"] = (
                    "Executed commitments require execution details."
                )
            if self.voided_by_id or self.voided_at or self.void_reason:
                errors["status"] = (
                    "Executed commitments cannot have void details."
                )
        elif self.status == self.Status.VOID:
            if not all(
                (
                    self.executed_by_id,
                    self.executed_at,
                    self.voided_by_id,
                    self.voided_at,
                    self.void_reason,
                )
            ):
                errors["status"] = (
                    "Voided commitments require execution and void details."
                )

        active_total = self._active_line_total()
        if self.current_amount != active_total:
            errors["current_amount"] = (
                "Current amount must equal the active commitment-line total."
            )
        if (
            self.status in {self.Status.EXECUTED, self.Status.VOID}
            and self.original_amount != active_total
        ):
            errors["original_amount"] = (
                "Original amount must equal the executed line total."
            )
        for field_name in (
            "created_by",
            "updated_by",
            "executed_by",
            "voided_by",
        ):
            _actor_belongs_to_organization(
                instance=self,
                field_name=field_name,
                errors=errors,
            )
        if errors:
            raise ValidationError(errors)

    def delete(self, *args, **kwargs):
        with transaction.atomic(using=self._database_alias()):
            current = (
                type(self)
                ._base_manager.using(self._database_alias())
                .select_for_update()
                .filter(pk=self.pk)
                .values("status")
                .first()
            )
            if current is not None and current["status"] != self.Status.DRAFT:
                raise ValidationError(
                    "Executed and voided commitments cannot be deleted."
                )
            if CommitmentLine._base_manager.using(
                self._database_alias()
            ).filter(commitment_id=self.pk).exists():
                raise ValidationError(
                    "A draft commitment with dependent lines cannot be deleted."
                )
            return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.project}: {self.commitment_number}"


class CommitmentLine(OrganizationScopedModel):
    objects = FinancialHistoryManager()

    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="commitment_lines",
    )
    commitment = models.ForeignKey(
        ProjectCommitment,
        on_delete=models.PROTECT,
        related_name="lines",
    )
    project_cost_code = models.ForeignKey(
        ProjectCostCode,
        on_delete=models.PROTECT,
        related_name="commitment_lines",
    )
    line_number = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )
    description = models.CharField(max_length=500)
    quantity = models.DecimalField(max_digits=20, decimal_places=4)
    unit_cost = models.DecimalField(max_digits=20, decimal_places=4)
    amount = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        editable=False,
        validators=[validate_nonnegative_finite_decimal],
    )
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="created_commitment_lines",
    )
    updated_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="updated_commitment_lines",
    )

    class Meta:
        ordering = ["commitment_id", "line_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["commitment", "line_number"],
                name="cc_cline_commit_line_uniq",
            ),
            models.CheckConstraint(
                condition=models.Q(line_number__gte=1),
                name="cc_cline_number_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(quantity__gt=Decimal("0"))
                    & models.Q(quantity__lte=MAX_QUANTITY)
                ),
                name="cc_cline_quantity_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(unit_cost__gte=Decimal("0"))
                    & models.Q(unit_cost__lte=MAX_UNIT_COST)
                ),
                name="cc_cline_unit_cost_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(amount__gte=ZERO_MONEY)
                    & models.Q(amount__lte=MAX_MONEY)
                ),
                name="cc_cline_amount_range",
            ),
        ]
        indexes = [
            models.Index(
                fields=[
                    "organization",
                    "commitment",
                    "is_active",
                    "line_number",
                ],
                name="cc_cline_org_commit",
            ),
            models.Index(
                fields=["organization", "project_cost_code", "is_active"],
                name="cc_cline_org_pcc",
            ),
        ]

    @staticmethod
    def calculate_amount(quantity, unit_cost):
        if isinstance(quantity, (bool, float)):
            raise ValidationError(
                {"quantity": "Enter a decimal quantity."}
            )
        if isinstance(unit_cost, (bool, float)):
            raise ValidationError(
                {"unit_cost": "Enter a decimal unit cost."}
            )
        try:
            quantity_value = (
                quantity
                if isinstance(quantity, Decimal)
                else Decimal(str(quantity))
            )
            unit_cost_value = (
                unit_cost
                if isinstance(unit_cost, Decimal)
                else Decimal(str(unit_cost))
            )
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValidationError(
                {"amount": "Quantity and unit cost must be decimal values."}
            ) from exc
        if not quantity_value.is_finite() or quantity_value <= 0:
            raise ValidationError(
                {"quantity": "Quantity must be a finite value greater than zero."}
            )
        if not unit_cost_value.is_finite() or unit_cost_value < 0:
            raise ValidationError(
                {"unit_cost": "Unit cost must be a finite nonnegative value."}
            )
        try:
            with localcontext() as context:
                context.prec = 50
                result = (quantity_value * unit_cost_value).quantize(
                    MONEY_QUANTUM,
                    rounding=ROUND_HALF_UP,
                )
        except InvalidOperation as exc:
            raise ValidationError(
                {"amount": "Calculated amount is outside the supported range."}
            ) from exc
        if result > MAX_MONEY:
            raise ValidationError(
                {"amount": "Calculated amount is outside the supported range."}
            )
        return result

    def _normalize_fields(self):
        self.description = normalize_text(self.description)
        self.amount = self.calculate_amount(self.quantity, self.unit_cost)

    def clean(self):
        super().clean()
        errors = {}
        database_alias = self._database_alias()
        commitment = None
        assignment = None
        if not self.description:
            errors["description"] = "Line description is required."
        if self.organization_id and self.commitment_id:
            commitment = (
                ProjectCommitment.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(
                    pk=self.commitment_id,
                    project__organization_id=self.organization_id,
                    vendor__organization_id=self.organization_id,
                )
                .only("id", "project_id", "status")
                .first()
            )
            if commitment is None:
                errors["commitment"] = (
                    "Commitment must belong to the same organization."
                )
        if self.organization_id and self.project_cost_code_id:
            assignment = (
                ProjectCostCode.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(
                    pk=self.project_cost_code_id,
                    project__organization_id=self.organization_id,
                    phase__organization_id=self.organization_id,
                    cost_code__organization_id=self.organization_id,
                )
                .select_related("phase", "cost_code")
                .only(
                    "id",
                    "project_id",
                    "is_active",
                    "phase__project_id",
                    "cost_code__is_active",
                )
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
        if commitment and assignment:
            if commitment.project_id != assignment.project_id:
                errors["project_cost_code"] = (
                    "Project cost code must belong to the commitment project."
                )

        original = None
        if self.pk:
            original = (
                type(self)
                ._base_manager.using(database_alias)
                .filter(pk=self.pk)
                .values(
                    "commitment_id",
                    "project_cost_code_id",
                    "line_number",
                    "description",
                    "quantity",
                    "unit_cost",
                    "amount",
                    "notes",
                    "is_active",
                )
                .first()
            )
        if commitment:
            if original is None:
                if commitment.status != ProjectCommitment.Status.DRAFT:
                    errors["commitment"] = (
                        "Lines can only be added to a draft commitment."
                    )
            else:
                if self.commitment_id != original["commitment_id"]:
                    errors["commitment"] = (
                        "A commitment line cannot be moved to another commitment."
                    )
                if commitment.status != ProjectCommitment.Status.DRAFT:
                    mutable_fields = (
                        "project_cost_code_id",
                        "line_number",
                        "description",
                        "quantity",
                        "unit_cost",
                        "amount",
                        "notes",
                        "is_active",
                    )
                    if any(
                        getattr(self, field_name) != original[field_name]
                        for field_name in mutable_fields
                    ):
                        errors["commitment"] = (
                            "Executed and voided commitment lines are immutable."
                        )
        assignment_changed = (
            original is None
            or self.project_cost_code_id
            != original["project_cost_code_id"]
        )
        if assignment_changed and assignment and (
            not assignment.is_active or not assignment.cost_code.is_active
        ):
            errors["project_cost_code"] = (
                "Select an active project cost code with an active catalog code."
            )
        for field_name in ("created_by", "updated_by"):
            _actor_belongs_to_organization(
                instance=self,
                field_name=field_name,
                errors=errors,
            )
        if errors:
            raise ValidationError(errors)

    @transaction.atomic
    def save(self, *args, **kwargs):
        database_alias = self._database_alias()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            update_fields = set(update_fields)
            if update_fields & {"quantity", "unit_cost"}:
                update_fields.add("amount")
            kwargs["update_fields"] = update_fields
        parent = (
            ProjectCommitment._base_manager.using(database_alias)
            .select_for_update()
            .filter(pk=self.commitment_id)
            .first()
        )
        if parent is None:
            raise ValidationError(
                {"commitment": "Select a valid commitment."}
            )
        if (
            not self._state.adding
            and parent.status != ProjectCommitment.Status.DRAFT
        ):
            raise ValidationError(
                "Executed and voided commitment lines are immutable."
            )
        result = super().save(*args, **kwargs)
        total = (
            type(self)
            ._base_manager.using(database_alias)
            .filter(
                commitment_id=parent.pk,
                organization_id=parent.organization_id,
                is_active=True,
            )
            .aggregate(total=Sum("amount"))["total"]
            or ZERO_MONEY
        ).quantize(MONEY_QUANTUM)
        parent.current_amount = total
        parent.updated_by_id = self.updated_by_id
        parent.save(
            update_fields=["current_amount", "updated_by", "updated_at"]
        )
        return result

    def delete(self, *args, **kwargs):
        with transaction.atomic(using=self._database_alias()):
            parent = (
                ProjectCommitment._base_manager.using(self._database_alias())
                .select_for_update()
                .filter(pk=self.commitment_id)
                .first()
            )
            if (
                parent is None
                or parent.status != ProjectCommitment.Status.DRAFT
            ):
                raise ValidationError(
                    "Executed and voided commitment lines cannot be deleted."
                )
            result = super().delete(*args, **kwargs)
            total = (
                type(self)
                ._base_manager.using(self._database_alias())
                .filter(
                    commitment_id=self.commitment_id,
                    organization_id=self.organization_id,
                    is_active=True,
                )
                .aggregate(total=Sum("amount"))["total"]
                or ZERO_MONEY
            ).quantize(MONEY_QUANTUM)
            parent.current_amount = total
            parent.updated_by_id = self.updated_by_id
            parent.save(
                update_fields=[
                    "current_amount",
                    "updated_by",
                    "updated_at",
                ]
            )
            return result

    def __str__(self):
        return f"{self.commitment} / line {self.line_number}"
