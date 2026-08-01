from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import F, Q
from rest_framework import filters, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.permissions import HasWorkspace, VerifiedUser, request_membership
from cost_control.models import (
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectCostCode,
)
from cost_control.services.foundation import (
    deactivate_foundation_record,
    validation_message_dict,
)
from cost_control.services.hierarchy import build_hierarchy
from cost_control.services.reordering import reorder_phases

from .filters import (
    StrictOrderingFilter,
    parse_boolean,
    scoped_lookup,
    validate_choice,
    validate_search,
)
from .pagination import CostControlPagination
from .permissions import CostControlAccess
from .serializers import (
    CostCodeReadSerializer,
    CostCodeWriteSerializer,
    EntityReadSerializer,
    EntityWriteSerializer,
    PhaseReadSerializer,
    PhaseReorderSerializer,
    PhaseWriteSerializer,
    ProjectCostCodeReadSerializer,
    ProjectCostCodeWriteSerializer,
    ProjectReadSerializer,
    ProjectWriteSerializer,
)


class FoundationViewSet(viewsets.GenericViewSet):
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
    write_serializer_class = None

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

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return self.write_serializer_class
        return self.read_serializer_class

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
            data = self._read_data(page, many=True)
            return self.get_paginated_response(data)
        return Response(self._read_data(queryset, many=True))

    def retrieve(self, request, *args, **kwargs):
        return Response(self._read_data(self.get_object()))

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return Response(
            self._read_data(instance),
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return Response(self._read_data(instance))

    @action(detail=True, methods=["post"])
    def deactivate(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance = deactivate_foundation_record(instance)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                validation_message_dict(error)
            ) from None
        return Response(self._read_data(instance))

    def _include_inactive(self):
        raw = self.request.query_params.get("include_inactive")
        return (
            parse_boolean(raw, field_name="include_inactive")
            if raw is not None
            else False
        )


class EntityViewSet(FoundationViewSet):
    read_serializer_class = EntityReadSerializer
    write_serializer_class = EntityWriteSerializer
    search_fields = [
        "code",
        "legal_name",
        "display_name",
        "entity_type",
        "external_id",
    ]
    ordering_fields = [
        "code",
        "legal_name",
        "display_name",
        "entity_type",
        "status",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["code", "id"]

    def get_queryset(self):
        validate_search(self.request)
        queryset = Entity.objects.for_org(self.organization)
        params = self.request.query_params
        entity_status = params.get("status")
        if entity_status:
            validate_choice(
                entity_status,
                choices=Entity.Status.choices,
                field_name="status",
            )
            queryset = queryset.filter(status=entity_status)
        elif self.action == "list" and not self._include_inactive():
            queryset = queryset.filter(status=Entity.Status.ACTIVE)
        entity_type = params.get("entity_type")
        if entity_type:
            queryset = queryset.filter(entity_type__iexact=entity_type.strip())
        return queryset


class ProjectViewSet(FoundationViewSet):
    read_serializer_class = ProjectReadSerializer
    write_serializer_class = ProjectWriteSerializer
    search_fields = [
        "code",
        "name",
        "description",
        "project_type",
        "external_id",
    ]
    ordering_fields = [
        "code",
        "name",
        "project_type",
        "status",
        "start_date",
        "target_completion_date",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["code", "id"]

    def _scoped_entities(self):
        return Entity.objects.for_org(self.organization)

    def get_queryset(self):
        validate_search(self.request)
        queryset = (
            Project.objects.for_org(self.organization)
            .filter(entity__organization=self.organization)
            .select_related("entity")
        )
        params = self.request.query_params
        entity_id = params.get("entity")
        if entity_id:
            entity = scoped_lookup(
                self._scoped_entities(),
                entity_id,
                field_name="entity",
                detail="Entity not found.",
            )
            queryset = queryset.filter(entity=entity)
        project_status = params.get("status")
        if project_status:
            validate_choice(
                project_status,
                choices=Project.Status.choices,
                field_name="status",
            )
            queryset = queryset.filter(status=project_status)
        elif self.action == "list" and not self._include_inactive():
            queryset = queryset.filter(status=Project.Status.ACTIVE)
        project_type = params.get("project_type")
        if project_type:
            queryset = queryset.filter(
                project_type__iexact=project_type.strip()
            )
        return queryset


class PhaseViewSet(FoundationViewSet):
    read_serializer_class = PhaseReadSerializer
    write_serializer_class = PhaseWriteSerializer
    search_fields = ["code", "name", "description"]
    ordering_fields = [
        "sort_order",
        "code",
        "name",
        "status",
        "start_date",
        "target_end_date",
        "actual_end_date",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["sort_order", "code", "id"]

    def _scoped_projects(self):
        return (
            Project.objects.for_org(self.organization)
            .filter(entity__organization=self.organization)
        )

    def get_queryset(self):
        validate_search(self.request)
        queryset = (
            Phase.objects.for_org(self.organization)
            .filter(
                project__organization=self.organization,
                project__entity__organization=self.organization,
            )
            .select_related("project")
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
        phase_status = params.get("status")
        if phase_status:
            validate_choice(
                phase_status,
                choices=Phase.Status.choices,
                field_name="status",
            )
            queryset = queryset.filter(status=phase_status)
        elif self.action == "list" and not self._include_inactive():
            queryset = queryset.filter(status=Phase.Status.ACTIVE)
        return queryset

    @action(detail=False, methods=["post"])
    def reorder(self, request, *args, **kwargs):
        serializer = PhaseReorderSerializer(
            data=request.data,
            context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        project = scoped_lookup(
            self._scoped_projects(),
            serializer.validated_data["project"],
            field_name="project",
            detail="Project not found.",
        )
        try:
            phases = reorder_phases(
                organization=self.organization,
                project=project,
                ordered_phase_ids=serializer.validated_data[
                    "ordered_phase_ids"
                ],
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                validation_message_dict(error)
            ) from None
        return Response(self._read_data(phases, many=True))


class CostCodeViewSet(FoundationViewSet):
    read_serializer_class = CostCodeReadSerializer
    write_serializer_class = CostCodeWriteSerializer
    search_fields = [
        "code",
        "name",
        "description",
        "external_id",
    ]
    ordering_fields = [
        "sort_order",
        "code",
        "name",
        "is_active",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["sort_order", "code", "id"]

    def _scoped_cost_codes(self):
        return (
            CostCode.objects.for_org(self.organization)
            .filter(
                Q(parent__isnull=True)
                | Q(parent__organization=self.organization)
            )
        )

    def get_queryset(self):
        validate_search(self.request)
        queryset = self._scoped_cost_codes().select_related("parent")
        params = self.request.query_params
        active = params.get("is_active")
        if active is not None:
            queryset = queryset.filter(
                is_active=parse_boolean(active, field_name="is_active")
            )
        elif self.action in {"list", "hierarchy"} and not self._include_inactive():
            queryset = queryset.filter(is_active=True)
        parent_id = params.get("parent")
        if parent_id:
            if parent_id.strip().lower() == "root":
                queryset = queryset.filter(parent__isnull=True)
            else:
                parent = scoped_lookup(
                    self._scoped_cost_codes(),
                    parent_id,
                    field_name="parent",
                    detail="Parent cost code not found.",
                )
                queryset = queryset.filter(parent=parent)
        return queryset

    @action(detail=False, methods=["get"])
    def hierarchy(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        serialized = self._read_data(queryset, many=True)
        try:
            results = build_hierarchy(serialized)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                validation_message_dict(error)
            ) from None
        return Response({"count": len(serialized), "results": results})


class ProjectCostCodeViewSet(FoundationViewSet):
    read_serializer_class = ProjectCostCodeReadSerializer
    write_serializer_class = ProjectCostCodeWriteSerializer
    search_fields = [
        "project_alias",
        "description_override",
        "cost_code__code",
        "cost_code__name",
    ]
    ordering_fields = [
        "phase__sort_order",
        "sort_order",
        "project_alias",
        "cost_code__code",
        "is_active",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = [
        "phase__sort_order",
        "sort_order",
        "cost_code__code",
        "id",
    ]

    def _scoped_projects(self):
        return (
            Project.objects.for_org(self.organization)
            .filter(entity__organization=self.organization)
        )

    def _scoped_phases(self):
        return (
            Phase.objects.for_org(self.organization)
            .filter(
                project__organization=self.organization,
                project__entity__organization=self.organization,
            )
        )

    def get_queryset(self):
        validate_search(self.request)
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
            .select_related("project", "phase", "cost_code")
        )
        params = self.request.query_params
        project_id = params.get("project")
        if self.action == "list" and not project_id:
            raise serializers.ValidationError(
                {"project": "This query parameter is required."}
            )
        project = None
        if project_id:
            project = scoped_lookup(
                self._scoped_projects(),
                project_id,
                field_name="project",
                detail="Project not found.",
            )
            queryset = queryset.filter(project=project)
        phase_id = params.get("phase")
        if phase_id:
            phase = scoped_lookup(
                self._scoped_phases(),
                phase_id,
                field_name="phase",
                detail="Phase not found.",
            )
            if project is not None and phase.project_id != project.pk:
                raise NotFound("Phase not found.")
            queryset = queryset.filter(phase=phase)
        active = params.get("is_active")
        if active is not None:
            queryset = queryset.filter(
                is_active=parse_boolean(active, field_name="is_active")
            )
        elif self.action == "list" and not self._include_inactive():
            queryset = queryset.filter(is_active=True)
        return queryset
