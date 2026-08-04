from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import F, Q
from rest_framework import filters, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.models import AuditEvent
from core.permissions import HasWorkspace, VerifiedUser, request_membership
from cost_control.models import (
    CommitmentLine,
    Project,
    ProjectCommitment,
    ProjectCostCode,
    Vendor,
    VendorContact,
)
from cost_control.services.commitments import (
    CommitmentConflict,
    add_commitment_line,
    create_draft_commitment,
    deactivate_commitment_line,
    execute_commitment,
    get_commitment_financial_summary,
    update_commitment_line,
    update_draft_commitment,
    void_commitment,
)
from cost_control.services.foundation import validation_message_dict
from cost_control.services.vendors import (
    VendorConflict,
    create_vendor,
    create_vendor_contact,
    deactivate_vendor,
    deactivate_vendor_contact,
    make_primary_vendor_contact,
    reactivate_vendor,
    update_vendor,
    update_vendor_contact,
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
from .vendor_commitment_serializers import (
    CommitmentHistorySerializer,
    CommitmentLineReadSerializer,
    CommitmentLineUpdateSerializer,
    CommitmentLineWriteSerializer,
    CommitmentVoidSerializer,
    EmptyActionSerializer,
    ProjectCommitmentReadSerializer,
    ProjectCommitmentWriteSerializer,
    VendorContactCreateSerializer,
    VendorContactReadSerializer,
    VendorContactUpdateSerializer,
    VendorReadSerializer,
    VendorWriteSerializer,
)


class CommitmentApiConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "commitment_conflict"

    def __init__(self, conflict):
        code = getattr(conflict, "code", self.default_code)
        message = getattr(conflict, "message", str(conflict))
        super().__init__(
            {"code": code, "detail": message},
            code=code,
        )


class VendorApiConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "vendor_conflict"

    def __init__(self, conflict):
        code = getattr(conflict, "code", self.default_code)
        message = getattr(conflict, "message", str(conflict))
        super().__init__(
            {"code": code, "detail": message},
            code=code,
        )


def _validation_detail(error):
    details = validation_message_dict(error)
    if "__all__" in details:
        details["detail"] = details.pop("__all__")
    return details


def _call_vendor_service(service, **kwargs):
    try:
        return service(**kwargs)
    except VendorConflict as conflict:
        raise VendorApiConflict(conflict) from None
    except DjangoValidationError as error:
        raise serializers.ValidationError(_validation_detail(error)) from None


def _call_commitment_service(service, **kwargs):
    try:
        return service(**kwargs)
    except CommitmentConflict as conflict:
        raise CommitmentApiConflict(conflict) from None
    except DjangoValidationError as error:
        raise serializers.ValidationError(_validation_detail(error)) from None


def _decimal_safe(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: _decimal_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_decimal_safe(item) for item in value]
    return value


class VendorCommitmentTenantViewSet(viewsets.GenericViewSet):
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

    def _include_inactive(self):
        raw = self.request.query_params.get("include_inactive")
        return (
            parse_boolean(raw, field_name="include_inactive")
            if raw is not None
            else False
        )


class VendorViewSet(VendorCommitmentTenantViewSet):
    read_serializer_class = VendorReadSerializer
    search_fields = [
        "vendor_code",
        "legal_name",
        "display_name",
        "email",
        "phone",
        "city",
        "state_or_region",
    ]
    ordering_fields = [
        "vendor_code",
        "legal_name",
        "display_name",
        "vendor_type",
        "is_active",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["vendor_code", "id"]
    cost_control_capabilities = {
        "create": CostControlCapability.MANAGE_VENDORS,
        "partial_update": CostControlCapability.MANAGE_VENDORS,
        "deactivate": CostControlCapability.MANAGE_VENDOR_STATUS,
        "reactivate": CostControlCapability.MANAGE_VENDOR_STATUS,
    }

    def get_serializer_class(self):
        if self.action in {"create", "partial_update"}:
            return VendorWriteSerializer
        if self.action in {"deactivate", "reactivate"}:
            return EmptyActionSerializer
        return self.read_serializer_class

    def get_queryset(self):
        validate_search(self.request)
        queryset = Vendor.objects.for_org(self.organization)
        if self.action != "list":
            return queryset

        params = self.request.query_params
        vendor_type = params.get("vendor_type")
        if vendor_type:
            validate_choice(
                vendor_type,
                choices=Vendor.Type.choices,
                field_name="vendor_type",
            )
            queryset = queryset.filter(vendor_type=vendor_type)

        active = params.get("is_active")
        if active is not None:
            queryset = queryset.filter(
                is_active=parse_boolean(active, field_name="is_active")
            )
        elif not self._include_inactive():
            queryset = queryset.filter(is_active=True)
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vendor = _call_vendor_service(
            create_vendor,
            organization=self.organization,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            self._read_data(vendor),
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        vendor = self.get_object()
        serializer = self.get_serializer(
            vendor,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        vendor = _call_vendor_service(
            update_vendor,
            organization=self.organization,
            actor=request.user,
            vendor=vendor,
            **serializer.validated_data,
        )
        return Response(self._read_data(vendor))

    @action(detail=True, methods=["post"])
    def deactivate(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vendor = _call_vendor_service(
            deactivate_vendor,
            organization=self.organization,
            actor=request.user,
            vendor=self.get_object(),
        )
        return Response(self._read_data(vendor))

    @action(detail=True, methods=["post"])
    def reactivate(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vendor = _call_vendor_service(
            reactivate_vendor,
            organization=self.organization,
            actor=request.user,
            vendor=self.get_object(),
        )
        return Response(self._read_data(vendor))


class VendorContactViewSet(VendorCommitmentTenantViewSet):
    read_serializer_class = VendorContactReadSerializer
    search_fields = ["first_name", "last_name", "title", "email", "phone"]
    ordering_fields = [
        "last_name",
        "first_name",
        "is_primary",
        "is_active",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["-is_primary", "last_name", "first_name", "id"]
    cost_control_capabilities = {
        "create": CostControlCapability.MANAGE_VENDORS,
        "partial_update": CostControlCapability.MANAGE_VENDORS,
        "make_primary": CostControlCapability.MANAGE_VENDORS,
        "deactivate": CostControlCapability.MANAGE_VENDORS,
    }

    def get_serializer_class(self):
        if self.action == "create":
            return VendorContactCreateSerializer
        if self.action == "partial_update":
            return VendorContactUpdateSerializer
        if self.action in {"deactivate", "make_primary"}:
            return EmptyActionSerializer
        return self.read_serializer_class

    def _scoped_vendors(self):
        return Vendor.objects.for_org(self.organization)

    def _nested_vendor(self):
        if not hasattr(self, "_nested_vendor_cache"):
            vendor_id = self.kwargs.get("vendor_id")
            if vendor_id is None:
                raise serializers.ValidationError(
                    {"vendor": "Vendor context is required."}
                )
            self._nested_vendor_cache = scoped_lookup(
                self._scoped_vendors(),
                vendor_id,
                field_name="vendor",
                detail="Vendor not found.",
            )
        return self._nested_vendor_cache

    def get_queryset(self):
        validate_search(self.request)
        queryset = (
            VendorContact.objects.for_org(self.organization)
            .filter(vendor__organization=self.organization)
            .select_related("vendor", "created_by", "updated_by")
        )
        if self.action in {"list", "create"}:
            queryset = queryset.filter(vendor=self._nested_vendor())
        if self.action != "list":
            return queryset

        params = self.request.query_params
        active = params.get("is_active")
        if active is not None:
            queryset = queryset.filter(
                is_active=parse_boolean(active, field_name="is_active")
            )
        elif not self._include_inactive():
            queryset = queryset.filter(is_active=True)
        primary = params.get("is_primary")
        if primary is not None:
            queryset = queryset.filter(
                is_primary=parse_boolean(primary, field_name="is_primary")
            )
        return queryset

    def create(self, request, *args, **kwargs):
        vendor = self._nested_vendor()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contact = _call_vendor_service(
            create_vendor_contact,
            organization=self.organization,
            actor=request.user,
            vendor=vendor,
            **serializer.validated_data,
        )
        return Response(
            self._read_data(contact),
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        contact = self.get_object()
        serializer = self.get_serializer(
            contact,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        contact = _call_vendor_service(
            update_vendor_contact,
            organization=self.organization,
            actor=request.user,
            contact=contact,
            **serializer.validated_data,
        )
        return Response(self._read_data(contact))

    @action(detail=True, methods=["post"])
    def deactivate(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contact = _call_vendor_service(
            deactivate_vendor_contact,
            organization=self.organization,
            actor=request.user,
            contact=self.get_object(),
        )
        return Response(self._read_data(contact))

    @action(
        detail=True,
        methods=["post"],
        url_path="make-primary",
        url_name="make-primary",
    )
    def make_primary(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contact = _call_vendor_service(
            make_primary_vendor_contact,
            organization=self.organization,
            actor=request.user,
            contact=self.get_object(),
        )
        return Response(self._read_data(contact))


class ProjectCommitmentViewSet(VendorCommitmentTenantViewSet):
    read_serializer_class = ProjectCommitmentReadSerializer
    search_fields = [
        "commitment_number",
        "title",
        "description",
        "external_reference",
        "vendor__vendor_code",
        "vendor__legal_name",
        "vendor__display_name",
    ]
    ordering_fields = [
        "commitment_number",
        "title",
        "commitment_type",
        "status",
        "executed_date",
        "start_date",
        "completion_date",
        "original_amount",
        "current_amount",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["commitment_number", "id"]
    cost_control_capabilities = {
        "create": CostControlCapability.MANAGE_COMMITMENT_DRAFT,
        "partial_update": CostControlCapability.MANAGE_COMMITMENT_DRAFT,
        "execute": CostControlCapability.MANAGE_COMMITMENT_LIFECYCLE,
        "void": CostControlCapability.MANAGE_COMMITMENT_LIFECYCLE,
    }

    def get_serializer_class(self):
        if self.action in {"create", "partial_update"}:
            return ProjectCommitmentWriteSerializer
        if self.action == "void":
            return CommitmentVoidSerializer
        if self.action == "execute":
            return EmptyActionSerializer
        return self.read_serializer_class

    def _scoped_projects(self):
        return Project.objects.for_org(self.organization).filter(
            entity__organization=self.organization
        )

    def _nested_project(self):
        if not hasattr(self, "_nested_project_cache"):
            project_id = self.kwargs.get("project_id")
            if project_id is None:
                raise serializers.ValidationError(
                    {"project": "Project context is required."}
                )
            self._nested_project_cache = scoped_lookup(
                self._scoped_projects(),
                project_id,
                field_name="project",
                detail="Project not found.",
            )
        return self._nested_project_cache

    def _scoped_vendors(self):
        return Vendor.objects.for_org(self.organization)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.kwargs.get("project_id") is not None:
            context["project"] = self._nested_project()
        return context

    def get_queryset(self):
        validate_search(self.request)
        queryset = (
            ProjectCommitment.objects.for_org(self.organization)
            .filter(
                project__organization=self.organization,
                project__entity__organization=self.organization,
                vendor__organization=self.organization,
            )
            .select_related(
                "project",
                "vendor",
                "created_by",
                "updated_by",
                "executed_by",
                "voided_by",
            )
        )
        if self.action in {"list", "create"}:
            queryset = queryset.filter(project=self._nested_project())
        if self.action != "list":
            return queryset

        params = self.request.query_params
        commitment_status = params.get("status")
        if commitment_status:
            validate_choice(
                commitment_status,
                choices=ProjectCommitment.Status.choices,
                field_name="status",
            )
            queryset = queryset.filter(status=commitment_status)
        commitment_type = params.get("commitment_type")
        if commitment_type:
            validate_choice(
                commitment_type,
                choices=ProjectCommitment.Type.choices,
                field_name="commitment_type",
            )
            queryset = queryset.filter(commitment_type=commitment_type)
        vendor_id = params.get("vendor")
        if vendor_id:
            vendor = scoped_lookup(
                self._scoped_vendors(),
                vendor_id,
                field_name="vendor",
                detail="Vendor not found.",
            )
            queryset = queryset.filter(vendor=vendor)
        return queryset

    def create(self, request, *args, **kwargs):
        project = self._nested_project()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        commitment = _call_commitment_service(
            create_draft_commitment,
            organization=self.organization,
            actor=request.user,
            project=project,
            **serializer.validated_data,
        )
        return Response(
            self._read_data(commitment),
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        commitment = self.get_object()
        serializer = self.get_serializer(
            commitment,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        commitment = _call_commitment_service(
            update_draft_commitment,
            organization=self.organization,
            actor=request.user,
            commitment=commitment,
            **serializer.validated_data,
        )
        return Response(self._read_data(commitment))

    @action(detail=True, methods=["post"])
    def execute(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        commitment = _call_commitment_service(
            execute_commitment,
            organization=self.organization,
            actor=request.user,
            commitment=self.get_object(),
        )
        return Response(self._read_data(commitment))

    @action(detail=True, methods=["post"])
    def void(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        commitment = _call_commitment_service(
            void_commitment,
            organization=self.organization,
            actor=request.user,
            commitment=self.get_object(),
            reason=serializer.validated_data["reason"],
        )
        return Response(self._read_data(commitment))

    @action(detail=True, methods=["get"])
    def summary(self, request, *args, **kwargs):
        summary = _call_commitment_service(
            get_commitment_financial_summary,
            organization=self.organization,
            actor=request.user,
            commitment=self.get_object(),
        )
        return Response(_decimal_safe(summary))

    @action(detail=True, methods=["get"])
    def history(self, request, *args, **kwargs):
        commitment = self.get_object()
        line_ids = [
            str(line_id)
            for line_id in (
                CommitmentLine.objects.for_org(self.organization)
                .filter(
                    commitment=commitment,
                    commitment__organization=self.organization,
                )
                .values_list("pk", flat=True)
            )
        ]
        events = (
            AuditEvent.objects.filter(organization=self.organization)
            .filter(
                Q(
                    object_type=commitment._meta.label_lower,
                    object_id=str(commitment.pk),
                )
                | Q(
                    object_type=CommitmentLine._meta.label_lower,
                    object_id__in=line_ids,
                )
            )
            .select_related("actor")
            .order_by("-occurred_at", "-id")
        )
        page = self.paginate_queryset(events)
        context = self.get_serializer_context()
        if page is not None:
            data = CommitmentHistorySerializer(
                page,
                many=True,
                context=context,
            ).data
            return self.get_paginated_response(data)
        return Response(
            CommitmentHistorySerializer(
                events,
                many=True,
                context=context,
            ).data
        )


class CommitmentLineViewSet(VendorCommitmentTenantViewSet):
    read_serializer_class = CommitmentLineReadSerializer
    search_fields = [
        "description",
        "notes",
        "project_cost_code__project_alias",
        "project_cost_code__description_override",
        "project_cost_code__cost_code__code",
        "project_cost_code__cost_code__name",
    ]
    ordering_fields = [
        "line_number",
        "description",
        "quantity",
        "unit_cost",
        "amount",
        "is_active",
        "project_cost_code__phase__sort_order",
        "project_cost_code__cost_code__code",
        "created_at",
        "updated_at",
        "id",
    ]
    ordering = ["line_number", "id"]
    cost_control_capabilities = {
        "create": CostControlCapability.MANAGE_COMMITMENT_DRAFT,
        "partial_update": CostControlCapability.MANAGE_COMMITMENT_DRAFT,
        "deactivate": CostControlCapability.MANAGE_COMMITMENT_DRAFT,
    }

    def get_serializer_class(self):
        if self.action == "create":
            return CommitmentLineWriteSerializer
        if self.action == "partial_update":
            return CommitmentLineUpdateSerializer
        if self.action == "deactivate":
            return EmptyActionSerializer
        return self.read_serializer_class

    def _scoped_commitments(self):
        return ProjectCommitment.objects.for_org(self.organization).filter(
            project__organization=self.organization,
            project__entity__organization=self.organization,
            vendor__organization=self.organization,
        )

    def _nested_commitment(self):
        if not hasattr(self, "_nested_commitment_cache"):
            commitment_id = self.kwargs.get("commitment_id")
            if commitment_id is None:
                raise serializers.ValidationError(
                    {"commitment": "Commitment context is required."}
                )
            self._nested_commitment_cache = scoped_lookup(
                self._scoped_commitments(),
                commitment_id,
                field_name="commitment",
                detail="Commitment not found.",
            )
        return self._nested_commitment_cache

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.kwargs.get("commitment_id") is not None:
            context["commitment"] = self._nested_commitment()
        return context

    def get_queryset(self):
        validate_search(self.request)
        queryset = (
            CommitmentLine.objects.for_org(self.organization)
            .filter(
                commitment__organization=self.organization,
                commitment__project__organization=self.organization,
                commitment__project__entity__organization=self.organization,
                commitment__vendor__organization=self.organization,
                project_cost_code__organization=self.organization,
                project_cost_code__project=F("commitment__project"),
                project_cost_code__phase__organization=self.organization,
                project_cost_code__phase__project=F("commitment__project"),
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
                "commitment",
                "commitment__project",
                "commitment__vendor",
                "project_cost_code",
                "project_cost_code__phase",
                "project_cost_code__cost_code",
                "created_by",
                "updated_by",
            )
        )
        if self.action in {"list", "create"}:
            queryset = queryset.filter(commitment=self._nested_commitment())
        if self.action != "list":
            return queryset

        params = self.request.query_params
        active = params.get("is_active")
        if active is not None:
            queryset = queryset.filter(
                is_active=parse_boolean(active, field_name="is_active")
            )
        elif not self._include_inactive():
            queryset = queryset.filter(is_active=True)

        project_cost_code_id = params.get("project_cost_code")
        if project_cost_code_id:
            project_cost_code = scoped_lookup(
                ProjectCostCode.objects.for_org(self.organization).filter(
                    project=self._nested_commitment().project,
                    project__organization=self.organization,
                    phase__organization=self.organization,
                    cost_code__organization=self.organization,
                ),
                project_cost_code_id,
                field_name="project_cost_code",
                detail="Project cost code not found.",
            )
            queryset = queryset.filter(project_cost_code=project_cost_code)
        return queryset

    def create(self, request, *args, **kwargs):
        commitment = self._nested_commitment()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        line = _call_commitment_service(
            add_commitment_line,
            organization=self.organization,
            actor=request.user,
            commitment=commitment,
            **serializer.validated_data,
        )
        return Response(
            self._read_data(line),
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        line = self.get_object()
        context = self.get_serializer_context()
        context["commitment"] = line.commitment
        serializer = self.get_serializer(
            line,
            data=request.data,
            partial=True,
            context=context,
        )
        serializer.is_valid(raise_exception=True)
        line = _call_commitment_service(
            update_commitment_line,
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
        line = _call_commitment_service(
            deactivate_commitment_line,
            organization=self.organization,
            actor=request.user,
            line=self.get_object(),
        )
        return Response(self._read_data(line))
