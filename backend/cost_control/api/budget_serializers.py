from collections.abc import Mapping
from decimal import Decimal

from django.db.models import F, Q
from rest_framework import serializers

from cost_control.models import (
    BudgetLine,
    Project,
    ProjectBudget,
    ProjectCostCode,
)
from cost_control.services.calculations import calculate_budget_line


def _money_field(field_name, **kwargs):
    model_field = BudgetLine._meta.get_field(field_name)
    return serializers.DecimalField(
        max_digits=model_field.max_digits,
        decimal_places=model_field.decimal_places,
        **kwargs,
    )


def _validate_nonnegative_money(value, *, label):
    if value is None:
        return value
    if not value.is_finite():
        raise serializers.ValidationError(f"{label} must be a finite amount.")
    if value < Decimal("0.00"):
        raise serializers.ValidationError(
            f"{label} must be zero or greater."
        )
    return value


class RejectAuthorityFieldsMixin:
    """Use an explicit request allowlist and reject tenant authority fields."""

    rejected_request_fields = frozenset({"organization"})

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        unknown_fields = set(data) - set(self.fields)
        rejected_fields = set(self.rejected_request_fields) & set(data)
        errors = {
            field_name: ["This field is not accepted."]
            for field_name in sorted(unknown_fields | rejected_fields)
        }
        if errors:
            raise serializers.ValidationError(errors)
        return super().to_internal_value(data)


class ProjectBudgetReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectBudget
        fields = [
            "id",
            "organization",
            "project",
            "name",
            "version_number",
            "status",
            "currency",
            "notes",
            "activated_at",
            "activated_by",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BudgetLineReadSerializer(serializers.ModelSerializer):
    calculations = serializers.SerializerMethodField()

    class Meta:
        model = BudgetLine
        fields = [
            "id",
            "organization",
            "budget",
            "project_cost_code",
            "original_amount",
            "forecast_to_complete",
            "notes",
            "sort_order",
            "is_active",
            "calculations",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_calculations(self, instance):
        return {
            key: format(value, "f")
            for key, value in calculate_budget_line(
                instance,
                providers=self.context.get("calculation_providers"),
            ).items()
        }


class ProjectBudgetCreateSerializer(
    RejectAuthorityFieldsMixin,
    serializers.ModelSerializer,
):
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.none(),
        error_messages={
            "does_not_exist": "Select a project in your organization.",
            "incorrect_type": "Enter a valid project identifier.",
        },
    )

    class Meta:
        model = ProjectBudget
        fields = [
            "project",
            "name",
            "version_number",
            "currency",
            "notes",
        ]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        if organization is not None:
            self.fields["project"].queryset = (
                Project.objects.for_org(organization)
                .filter(entity__organization=organization)
            )

    def validate_name(self, value):
        normalized = value.strip()
        if not normalized:
            raise serializers.ValidationError("Budget name is required.")
        return normalized

    def validate_version_number(self, value):
        if value < 1:
            raise serializers.ValidationError(
                "Version number must be a positive integer."
            )
        return value

    def validate_currency(self, value):
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise serializers.ValidationError(
                "Use a three-letter currency code."
            )
        return normalized

    def validate(self, attrs):
        attrs = super().validate(attrs)
        project = attrs.get("project")
        organization = self.context.get("organization")
        if organization is None:
            raise serializers.ValidationError(
                {"detail": "Workspace context is required."}
            )
        if project.organization_id != organization.pk:
            raise serializers.ValidationError(
                {"project": "Select a project in your organization."}
            )
        if attrs.get("currency") != project.currency:
            raise serializers.ValidationError(
                {
                    "currency": (
                        "Budget currency must match the selected project's "
                        "currency."
                    )
                }
            )
        return attrs


class ProjectBudgetUpdateSerializer(
    RejectAuthorityFieldsMixin,
    serializers.ModelSerializer,
):
    class Meta:
        model = ProjectBudget
        fields = ["name", "version_number", "currency", "notes"]

    def validate_name(self, value):
        normalized = value.strip()
        if not normalized:
            raise serializers.ValidationError("Budget name is required.")
        return normalized

    def validate_version_number(self, value):
        if value < 1:
            raise serializers.ValidationError(
                "Version number must be a positive integer."
            )
        return value

    def validate_currency(self, value):
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise serializers.ValidationError(
                "Use a three-letter currency code."
            )
        if self.instance and normalized != self.instance.project.currency:
            raise serializers.ValidationError(
                "Budget currency must match the project's currency."
            )
        return normalized


class BudgetLineCreateSerializer(
    RejectAuthorityFieldsMixin,
    serializers.ModelSerializer,
):
    budget = serializers.PrimaryKeyRelatedField(
        queryset=ProjectBudget.objects.none(),
        error_messages={
            "does_not_exist": "Select a budget in your organization.",
            "incorrect_type": "Enter a valid budget identifier.",
        },
    )
    project_cost_code = serializers.PrimaryKeyRelatedField(
        queryset=ProjectCostCode.objects.none(),
        error_messages={
            "does_not_exist": (
                "Select a project cost code in your organization."
            ),
            "incorrect_type": (
                "Enter a valid project cost-code identifier."
            ),
        },
    )

    class Meta:
        model = BudgetLine
        fields = [
            "budget",
            "project_cost_code",
            "original_amount",
            "forecast_to_complete",
            "notes",
            "sort_order",
        ]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        if organization is None:
            return
        self.fields["budget"].queryset = (
            ProjectBudget.objects.for_org(organization)
            .filter(
                project__organization=organization,
                project__entity__organization=organization,
            )
        )
        self.fields["project_cost_code"].queryset = (
            ProjectCostCode.objects.for_org(organization)
            .filter(
                project__organization=organization,
                project__entity__organization=organization,
                phase__organization=organization,
                phase__project=F("project"),
                cost_code__organization=organization,
            )
            .filter(
                Q(cost_code__parent__isnull=True)
                | Q(cost_code__parent__organization=organization)
            )
        )

    def validate_original_amount(self, value):
        return _validate_nonnegative_money(
            value,
            label="Original amount",
        )

    def validate_forecast_to_complete(self, value):
        return _validate_nonnegative_money(
            value,
            label="Forecast to complete",
        )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        organization = self.context.get("organization")
        if organization is None:
            raise serializers.ValidationError(
                {"detail": "Workspace context is required."}
            )
        budget = attrs["budget"]
        project_cost_code = attrs["project_cost_code"]
        if (
            budget.organization_id != organization.pk
            or project_cost_code.organization_id != organization.pk
            or project_cost_code.project_id != budget.project_id
            or project_cost_code.phase.organization_id != organization.pk
            or project_cost_code.phase.project_id != budget.project_id
            or project_cost_code.cost_code.organization_id != organization.pk
        ):
            raise serializers.ValidationError(
                {
                    "project_cost_code": (
                        "Project cost code must belong to the budget's "
                        "project."
                    )
                }
            )
        if (
            not project_cost_code.is_active
            or not project_cost_code.cost_code.is_active
        ):
            raise serializers.ValidationError(
                {
                    "project_cost_code": (
                        "Select an active project cost code with an active "
                        "catalog code for a new budget line."
                    )
                }
            )
        return attrs


class BudgetLineUpdateSerializer(
    RejectAuthorityFieldsMixin,
    serializers.ModelSerializer,
):
    class Meta:
        model = BudgetLine
        fields = [
            "original_amount",
            "forecast_to_complete",
            "notes",
            "sort_order",
        ]

    def validate_original_amount(self, value):
        return _validate_nonnegative_money(
            value,
            label="Original amount",
        )

    def validate_forecast_to_complete(self, value):
        return _validate_nonnegative_money(
            value,
            label="Forecast to complete",
        )


class ReasonSerializer(RejectAuthorityFieldsMixin, serializers.Serializer):
    reason = serializers.CharField(
        max_length=2000,
        trim_whitespace=True,
        allow_blank=False,
    )


class BudgetLineForecastSerializer(ReasonSerializer):
    forecast_to_complete = _money_field(
        "forecast_to_complete",
        allow_null=True,
    )

    def validate_forecast_to_complete(self, value):
        return _validate_nonnegative_money(
            value,
            label="Forecast to complete",
        )


class EmptyBudgetActionSerializer(
    RejectAuthorityFieldsMixin,
    serializers.Serializer,
):
    pass


class BudgetLineBulkEntrySerializer(
    RejectAuthorityFieldsMixin,
    serializers.Serializer,
):
    rejected_request_fields = frozenset({"organization", "budget"})
    project_cost_code = serializers.UUIDField()
    original_amount = _money_field("original_amount")
    forecast_to_complete = _money_field(
        "forecast_to_complete",
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    sort_order = serializers.IntegerField(required=False, min_value=0)

    def validate_original_amount(self, value):
        return _validate_nonnegative_money(
            value,
            label="Original amount",
        )

    def validate_forecast_to_complete(self, value):
        return _validate_nonnegative_money(
            value,
            label="Forecast to complete",
        )


class BudgetLineBulkUpsertSerializer(
    RejectAuthorityFieldsMixin,
    serializers.Serializer,
):
    rejected_request_fields = frozenset({"organization", "budget"})
    lines = BudgetLineBulkEntrySerializer(
        many=True,
        allow_empty=False,
        max_length=500,
    )

    def validate_lines(self, lines):
        organization = self.context.get("organization")
        budget = self.context.get("budget")
        if organization is None or budget is None:
            raise serializers.ValidationError(
                "Workspace and budget context are required."
            )

        errors = [{} for _line in lines]
        first_index_by_id = {}
        requested_ids = []
        for index, line in enumerate(lines):
            project_cost_code_id = line["project_cost_code"]
            first_index = first_index_by_id.get(project_cost_code_id)
            if first_index is not None:
                errors[index] = {
                    "project_cost_code": [
                        "Duplicate project cost code; first supplied at "
                        f"line {first_index + 1}."
                    ]
                }
            else:
                first_index_by_id[project_cost_code_id] = index
                requested_ids.append(project_cost_code_id)

        project_cost_codes = {
            item.pk: item
            for item in (
                ProjectCostCode.objects.for_org(organization)
                .filter(
                    pk__in=requested_ids,
                    project=budget.project,
                    project__organization=organization,
                    project__entity__organization=organization,
                    phase__organization=organization,
                    phase__project=budget.project,
                    cost_code__organization=organization,
                )
                .filter(
                    Q(cost_code__parent__isnull=True)
                    | Q(cost_code__parent__organization=organization)
                )
                .select_related("project", "phase", "cost_code")
            )
        }
        existing_project_cost_code_ids = set(
            BudgetLine.objects.for_org(organization)
            .filter(
                budget=budget,
                project_cost_code_id__in=requested_ids,
            )
            .values_list("project_cost_code_id", flat=True)
        )
        for index, line in enumerate(lines):
            if errors[index]:
                continue
            project_cost_code = project_cost_codes.get(
                line["project_cost_code"]
            )
            if project_cost_code is None:
                errors[index] = {
                    "project_cost_code": [
                        "Project cost code must belong to the budget's "
                        "project."
                    ]
                }
            elif (
                (
                    not project_cost_code.is_active
                    or not project_cost_code.cost_code.is_active
                )
                and project_cost_code.pk
                not in existing_project_cost_code_ids
            ):
                errors[index] = {
                    "project_cost_code": [
                        "Select an active project cost code with an active "
                        "catalog code for a new budget line."
                    ]
                }
            else:
                line["project_cost_code"] = project_cost_code

        if any(errors):
            raise serializers.ValidationError(errors)
        return lines
