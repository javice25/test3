from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import F, Q
from rest_framework import filters, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.permissions import HasWorkspace, VerifiedUser, request_membership
from cost_control.models import (
    BudgetLine,
    Phase,
    Project,
    ProjectBudget,
    ProjectCostCode,
)
from cost_control.services.budget import (
    BudgetConflict,
    activate_budget,
    archive_budget,
    bulk_upsert_budget_lines,
    create_budget,
    create_budget_line,
    deactivate_budget_line,
    update_budget_line_forecast,
    update_draft_budget,
    update_draft_budget_line,
)
from cost_control.services.calculations import (
    build_budget_summary,
    build_commitment_providers,
)
from cost_control.services.foundation import validation_message_dict

from .budget_serializers import (
    BudgetLineBulkUpsertSerializer,
    BudgetLineCreateSerializer,
    BudgetLineForecastSerializer,
    BudgetLineReadSerializer,
    BudgetLineUpdateSerializer,
    EmptyBudgetActionSerializer,
    ProjectBudgetCreateSerializer,
    ProjectBudgetReadSerializer,
    ProjectBudgetUpdateSerializer,
    ReasonSerializer,
)
from .filters import (
    StrictOrderingFilter,
    parse_boolean,
    scoped_lookup,
    validate_choice,
    validate_search,
)
from .pagination import CostControlPagination
from .permissions import CostControlAccess, CostControlCapability


class BudgetApiConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "budget_conflict"

    def __init__(self, conflict):
        super().__init__(
            {
                "code": conflict.code,
                "detail": conflict.message,
            },
            code=conflict.code,
        )


def _call_budget_service(service, **kwargs):
    try:
        return service(**kwargs)
    except BudgetConflict as conflict:
        raise BudgetApiConflict(conflict) from None
    except DjangoValidationError as error:
        details = validation_message_dict(error)
        if "__all__" in details:
            details["detail"] = details.pop("__all__")
        raise serializers.ValidationError(details) from None


def _decimal_safe(value):
    """Keep summary Decimal values exact when rendered as JSON."""

    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: _decimal_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_decimal_safe(item) for item in value]
    return value


class BudgetTenantViewSet(viewsets.GenericViewSet):
    permission_classes = [
        IsAuthenticated,
        VerifiedUser,
        HasWorkspace,
        CostControlAccess,
    ]
    http_method_names = ["get", "post", "patch", "head", "options"]
    pagination_class = CostControlPagination
    filter_backends = [filters.SearchFilter, StrictOrderingFilter]
    read_serializer_class = None

    def _membership(self):
        membership = request_membership(self.request)
        if membership is None:
            raise NotFound("Workspace not found.")
        return membership

    @property
    def organization(self):
        return self._membership().organization

    def get_serializer_context(self):
        context = super().get_serializer_context()
        membership = request_membership(self.request)
        if membership is not None:
            context["membership"] = membership
            context["organization"] = membership.organization
        return context

    def _read_data(self, instance, *, many=False):
        return self.read_serializer_class(
            instance,
            many=many,
            context=self.get_serializer_context(),
        ).data

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            return self.get_paginated_response(
                self._read_data(page, many=True)
            )
        return Response(self._read_data(queryset, many=True))

    def retrieve(self, request, *args, **kwargs):
        return Response(self._read_data(self.get_object()))


class ProjectBudgetViewSet(BudgetTenantViewSet):
    read_serializer_class = ProjectBudgetReadSerializer
    search_fields = ["name", "notes", "project__code", "project__name"]
    ordering_fields = [
        "version_number",
        "name",
        "status",
        "activated_at",
        "archived_at",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["project_id", "-version_number", "id"]
    cost_control_capabilities = {
        "create": CostControlCapability.MANAGE_BUDGET_DRAFT,
        "partial_update": CostControlCapability.MANAGE_BUDGET_DRAFT,
        "activate": CostControlCapability.MANAGE_BUDGET_LIFECYCLE,
        "archive": CostControlCapability.MANAGE_BUDGET_LIFECYCLE,
        "bulk_upsert_lines": CostControlCapability.MANAGE_BUDGET_DRAFT,
    }

    def get_serializer_class(self):
        if self.action == "create":
            return ProjectBudgetCreateSerializer
        if self.action == "partial_update":
            return ProjectBudgetUpdateSerializer
        if self.action == "archive":
            return ReasonSerializer
        if self.action == "activate":
            return EmptyBudgetActionSerializer
        if self.action == "bulk_upsert_lines":
            return BudgetLineBulkUpsertSerializer
        return self.read_serializer_class

    def _scoped_projects(self):
        return (
            Project.objects.for_org(self.organization)
            .filter(entity__organization=self.organization)
        )

    def get_queryset(self):
        validate_search(self.request)
        queryset = (
            ProjectBudget.objects.for_org(self.organization)
            .filter(
                project__organization=self.organization,
                project__entity__organization=self.organization,
            )
            .select_related("project", "activated_by", "archived_by")
        )
        params = self.request.query_params
        project_id = params.get("project")
        if self.action == "list" and not project_id:
            raise serializers.ValidationError(
                {"project": "This query parameter is required."}
            )
        if project_id:
            project = scoped_lookup(
                self._scoped_projects(),
                project_id,
                field_name="project",
                detail="Project not found.",
            )
            queryset = queryset.filter(project=project)

        budget_status = params.get("status")
        if budget_status:
            validate_choice(
                budget_status,
                choices=ProjectBudget.Status.choices,
                field_name="status",
            )
            queryset = queryset.filter(status=budget_status)

        version_number = params.get("version_number")
        if version_number is not None:
            try:
                version_number = serializers.IntegerField(
                    min_value=1
                ).run_validation(version_number)
            except serializers.ValidationError as error:
                raise serializers.ValidationError(
                    {"version_number": error.detail}
                ) from None
            queryset = queryset.filter(version_number=version_number)
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        budget = _call_budget_service(
            create_budget,
            organization=self.organization,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            self._read_data(budget),
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        budget = self.get_object()
        serializer = self.get_serializer(
            budget,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        budget = _call_budget_service(
            update_draft_budget,
            organization=self.organization,
            actor=request.user,
            budget=budget,
            **serializer.validated_data,
        )
        return Response(self._read_data(budget))

    @action(detail=True, methods=["post"])
    def activate(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        budget = _call_budget_service(
            activate_budget,
            organization=self.organization,
            actor=request.user,
            budget=self.get_object(),
        )
        return Response(self._read_data(budget))

    @action(detail=True, methods=["post"])
    def archive(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        budget = _call_budget_service(
            archive_budget,
            organization=self.organization,
            actor=request.user,
            budget=self.get_object(),
            reason=serializer.validated_data["reason"],
        )
        return Response(self._read_data(budget))

    @action(detail=True, methods=["get"])
    def summary(self, request, *args, **kwargs):
        summary = _call_budget_service(
            build_budget_summary,
            budget=self.get_object(),
        )
        return Response(_decimal_safe(summary))

    @action(
        detail=True,
        methods=["post"],
        url_path="lines/bulk-upsert",
        url_name="lines-bulk-upsert",
    )
    def bulk_upsert_lines(self, request, *args, **kwargs):
        budget = self.get_object()
        context = self.get_serializer_context()
        context["budget"] = budget
        serializer = self.get_serializer(
            data=request.data,
            context=context,
        )
        serializer.is_valid(raise_exception=True)
        result = _call_budget_service(
            bulk_upsert_budget_lines,
            organization=self.organization,
            actor=request.user,
            budget=budget,
            lines=serializer.validated_data["lines"],
        )
        lines = result["results"]
        read_context = self.get_serializer_context()
        if lines:
            read_context["calculation_providers"] = (
                build_commitment_providers(
                    organization=self.organization,
                    project=lines[0].budget.project_id,
                    project_cost_code_ids={
                        line.project_cost_code_id for line in lines
                    },
                )
            )
        return Response(
            {
                "count": len(lines),
                "created_count": result["created_count"],
                "updated_count": result["updated_count"],
                "results": BudgetLineReadSerializer(
                    lines,
                    many=True,
                    context=read_context,
                ).data,
            }
        )


class BudgetLineViewSet(BudgetTenantViewSet):
    read_serializer_class = BudgetLineReadSerializer
    search_fields = [
        "notes",
        "project_cost_code__project_alias",
        "project_cost_code__description_override",
        "project_cost_code__cost_code__code",
        "project_cost_code__cost_code__name",
    ]
    ordering_fields = [
        "sort_order",
        "original_amount",
        "forecast_to_complete",
        "is_active",
        "project_cost_code__phase__sort_order",
        "project_cost_code__cost_code__code",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = [
        "project_cost_code__phase__sort_order",
        "sort_order",
        "project_cost_code__cost_code__code",
        "id",
    ]
    cost_control_capabilities = {
        "create": CostControlCapability.MANAGE_BUDGET_DRAFT,
        "partial_update": CostControlCapability.MANAGE_BUDGET_DRAFT,
        "deactivate": CostControlCapability.MANAGE_BUDGET_DRAFT,
        "forecast": CostControlCapability.UPDATE_BUDGET_FORECAST,
    }

    def _read_data(self, instance, *, many=False):
        selected = list(instance) if many else [instance]
        context = self.get_serializer_context()
        if selected:
            project_id = selected[0].budget.project_id
            context["calculation_providers"] = build_commitment_providers(
                organization=self.organization,
                project=project_id,
                project_cost_code_ids={
                    line.project_cost_code_id for line in selected
                },
            )
        return self.read_serializer_class(
            selected if many else instance,
            many=many,
            context=context,
        ).data

    def get_serializer_class(self):
        if self.action == "create":
            return BudgetLineCreateSerializer
        if self.action == "partial_update":
            return BudgetLineUpdateSerializer
        if self.action == "forecast":
            return BudgetLineForecastSerializer
        if self.action == "deactivate":
            return EmptyBudgetActionSerializer
        return self.read_serializer_class

    def _scoped_budgets(self):
        return (
            ProjectBudget.objects.for_org(self.organization)
            .filter(
                project__organization=self.organization,
                project__entity__organization=self.organization,
            )
        )

    def _scoped_phases(self, *, budget=None):
        queryset = (
            Phase.objects.for_org(self.organization)
            .filter(
                project__organization=self.organization,
                project__entity__organization=self.organization,
            )
        )
        if budget is not None:
            queryset = queryset.filter(project=budget.project)
        return queryset

    def _scoped_project_cost_codes(self, *, budget=None):
        queryset = (
            ProjectCostCode.objects.for_org(self.organization)
            .filter(
                project__organization=self.organization,
                project__entity__organization=self.organization,
                phase__organization=self.organization,
                phase__project=F("project"),
                cost_code__organization=self.organization,
            )
            .filter(
                Q(cost_code__parent__isnull=True)
                | Q(cost_code__parent__organization=self.organization)
            )
        )
        if budget is not None:
            queryset = queryset.filter(project=budget.project)
        return queryset

    def get_queryset(self):
        validate_search(self.request)
        queryset = (
            BudgetLine.objects.for_org(self.organization)
            .filter(
                budget__organization=self.organization,
                budget__project__organization=self.organization,
                budget__project__entity__organization=self.organization,
                project_cost_code__organization=self.organization,
                project_cost_code__project=F("budget__project"),
                project_cost_code__phase__organization=self.organization,
                project_cost_code__phase__project=F("budget__project"),
                project_cost_code__cost_code__organization=self.organization,
            )
            .filter(
                Q(project_cost_code__cost_code__parent__isnull=True)
                | Q(
                    project_cost_code__cost_code__parent__organization=(
                        self.organization
                    )
                )
            )
            .select_related(
                "budget",
                "budget__project",
                "project_cost_code",
                "project_cost_code__phase",
                "project_cost_code__cost_code",
            )
        )
        params = self.request.query_params
        budget_id = params.get("budget")
        if self.action == "list" and not budget_id:
            raise serializers.ValidationError(
                {"budget": "This query parameter is required."}
            )
        budget = None
        if budget_id:
            budget = scoped_lookup(
                self._scoped_budgets(),
                budget_id,
                field_name="budget",
                detail="Budget not found.",
            )
            queryset = queryset.filter(budget=budget)

        phase_id = params.get("phase")
        if phase_id:
            phase = scoped_lookup(
                self._scoped_phases(budget=budget),
                phase_id,
                field_name="phase",
                detail="Phase not found.",
            )
            queryset = queryset.filter(project_cost_code__phase=phase)

        project_cost_code_id = params.get("project_cost_code")
        if project_cost_code_id:
            project_cost_code = scoped_lookup(
                self._scoped_project_cost_codes(budget=budget),
                project_cost_code_id,
                field_name="project_cost_code",
                detail="Project cost code not found.",
            )
            queryset = queryset.filter(project_cost_code=project_cost_code)

        active = params.get("is_active")
        if active is not None:
            queryset = queryset.filter(
                is_active=parse_boolean(active, field_name="is_active")
            )
        elif self.action == "list":
            include_inactive = params.get("include_inactive")
            if include_inactive is None or not parse_boolean(
                include_inactive,
                field_name="include_inactive",
            ):
                queryset = queryset.filter(is_active=True)
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        line = _call_budget_service(
            create_budget_line,
            organization=self.organization,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            self._read_data(line),
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        line = self.get_object()
        serializer = self.get_serializer(
            line,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        line = _call_budget_service(
            update_draft_budget_line,
            organization=self.organization,
            actor=request.user,
            line=line,
            **serializer.validated_data,
        )
        return Response(self._read_data(line))

    @action(detail=True, methods=["post"])
    def deactivate(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        line = _call_budget_service(
            deactivate_budget_line,
            organization=self.organization,
            actor=request.user,
            line=self.get_object(),
        )
        return Response(self._read_data(line))

    @action(detail=True, methods=["post"])
    def forecast(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        line = _call_budget_service(
            update_budget_line_forecast,
            organization=self.organization,
            actor=request.user,
            line=self.get_object(),
            forecast_to_complete=serializer.validated_data[
                "forecast_to_complete"
            ],
            reason=serializer.validated_data["reason"],
        )
        return Response(self._read_data(line))
