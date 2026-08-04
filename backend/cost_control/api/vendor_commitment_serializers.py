from collections.abc import Mapping
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import F, Q
from rest_framework import serializers

from core.models import AuditEvent
from cost_control.models import (
    CommitmentLine,
    ProjectCommitment,
    ProjectCostCode,
    Vendor,
    VendorContact,
)


class RejectProtectedFieldsMixin:
    """Reject unknown and server-owned fields instead of silently ignoring them."""

    rejected_request_fields = frozenset(
        {
            "id",
            "organization",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        }
    )

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        supplied = set(data)
        unknown = supplied - set(self.fields)
        rejected = supplied & set(self.rejected_request_fields)
        errors = {
            field_name: ["This field is not accepted."]
            for field_name in sorted(unknown | rejected)
        }
        if errors:
            raise serializers.ValidationError(errors)
        return super().to_internal_value(data)


def _organization_from_context(serializer):
    organization = serializer.context.get("organization")
    if organization is None:
        raise serializers.ValidationError(
            {"detail": "Workspace context is required."}
        )
    return organization


def _normalize_required_text(value, *, label):
    normalized = value.strip()
    if not normalized:
        raise serializers.ValidationError(f"{label} is required.")
    return normalized


def _normalize_email(value):
    if not value:
        return ""
    return get_user_model().objects.normalize_email(value.strip()).lower()


def _validate_finite_decimal(value, *, label, minimum, maximum=None):
    if not value.is_finite():
        raise serializers.ValidationError(f"{label} must be finite.")
    if value < minimum:
        comparator = "greater than zero" if minimum > 0 else "zero or greater"
        raise serializers.ValidationError(f"{label} must be {comparator}.")
    if maximum is not None and value > maximum:
        raise serializers.ValidationError(
            f"{label} must be {maximum} or less."
        )
    return value


class VendorReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vendor
        fields = [
            "id",
            "organization",
            "vendor_code",
            "legal_name",
            "display_name",
            "vendor_type",
            "tax_id_last_four",
            "email",
            "phone",
            "website",
            "address_line_1",
            "address_line_2",
            "city",
            "state_or_region",
            "postal_code",
            "country",
            "notes",
            "is_active",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = fields


class VendorWriteSerializer(
    RejectProtectedFieldsMixin,
    serializers.ModelSerializer,
):
    class Meta:
        model = Vendor
        fields = [
            "vendor_code",
            "legal_name",
            "display_name",
            "vendor_type",
            "tax_id_last_four",
            "email",
            "phone",
            "website",
            "address_line_1",
            "address_line_2",
            "city",
            "state_or_region",
            "postal_code",
            "country",
            "notes",
        ]
        validators = []

    def validate_vendor_code(self, value):
        normalized = _normalize_required_text(value, label="Vendor code").upper()
        organization = _organization_from_context(self)
        duplicates = Vendor.objects.for_org(organization).filter(
            vendor_code=normalized
        )
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(
                "Vendor code must be unique within your organization."
            )
        return normalized

    def validate_legal_name(self, value):
        return _normalize_required_text(value, label="Legal name")

    def validate_display_name(self, value):
        return value.strip()

    def validate_tax_id_last_four(self, value):
        normalized = value.strip()
        if normalized and (len(normalized) != 4 or not normalized.isdigit()):
            raise serializers.ValidationError(
                "Enter exactly the last four digits of the tax identifier."
            )
        return normalized

    def validate_email(self, value):
        return _normalize_email(value)

    def validate_country(self, value):
        normalized = value.strip().upper()
        if len(normalized) != 2 or not normalized.isalpha():
            raise serializers.ValidationError(
                "Use a two-letter country code."
            )
        return normalized


class VendorContactReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = VendorContact
        fields = [
            "id",
            "organization",
            "vendor",
            "first_name",
            "last_name",
            "title",
            "email",
            "phone",
            "is_primary",
            "is_active",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = fields


class VendorContactCreateSerializer(
    RejectProtectedFieldsMixin,
    serializers.ModelSerializer,
):
    class Meta:
        model = VendorContact
        fields = [
            "first_name",
            "last_name",
            "title",
            "email",
            "phone",
            "is_primary",
        ]
        validators = []

    def validate_first_name(self, value):
        return _normalize_required_text(value, label="First name")

    def validate_last_name(self, value):
        return _normalize_required_text(value, label="Last name")

    def validate_email(self, value):
        return _normalize_email(value)


class VendorContactUpdateSerializer(VendorContactCreateSerializer):
    class Meta(VendorContactCreateSerializer.Meta):
        fields = ["first_name", "last_name", "title", "email", "phone"]


class ProjectCommitmentReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectCommitment
        fields = [
            "id",
            "organization",
            "project",
            "vendor",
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
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
            "executed_by",
            "voided_by",
            "executed_at",
            "voided_at",
        ]
        read_only_fields = fields


class ProjectCommitmentWriteSerializer(
    RejectProtectedFieldsMixin,
    serializers.ModelSerializer,
):
    rejected_request_fields = RejectProtectedFieldsMixin.rejected_request_fields | {
        "project",
        "status",
        "original_amount",
        "current_amount",
        "void_reason",
        "executed_by",
        "voided_by",
        "executed_at",
        "voided_at",
    }
    vendor = serializers.PrimaryKeyRelatedField(
        queryset=Vendor.objects.none(),
        error_messages={
            "does_not_exist": "Select an active vendor in your organization.",
            "incorrect_type": "Enter a valid vendor identifier.",
        },
    )

    class Meta:
        model = ProjectCommitment
        fields = [
            "vendor",
            "commitment_number",
            "title",
            "commitment_type",
            "description",
            "executed_date",
            "start_date",
            "completion_date",
            "currency",
            "retention_percent",
            "payment_terms",
            "external_reference",
            "notes",
        ]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        if organization is not None:
            self.fields["vendor"].queryset = Vendor.objects.for_org(
                organization
            ).filter(is_active=True)

    @property
    def project(self):
        project = self.context.get("project")
        if project is None and self.instance is not None:
            project = self.instance.project
        if project is None:
            raise serializers.ValidationError(
                {"detail": "Project context is required."}
            )
        return project

    def validate_commitment_number(self, value):
        return _normalize_required_text(
            value,
            label="Commitment number",
        ).upper()

    def validate_title(self, value):
        return _normalize_required_text(value, label="Title")

    def validate_currency(self, value):
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise serializers.ValidationError(
                "Use a three-letter currency code."
            )
        if normalized != self.project.currency:
            raise serializers.ValidationError(
                "Commitment currency must match the project's currency."
            )
        return normalized

    def validate_retention_percent(self, value):
        return _validate_finite_decimal(
            value,
            label="Retention percent",
            minimum=Decimal("0.00"),
            maximum=Decimal("100.00"),
        )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        organization = _organization_from_context(self)
        project = self.project
        if project.organization_id != organization.pk:
            raise serializers.ValidationError(
                {"project": "Project not found."}
            )
        vendor = attrs.get(
            "vendor",
            self.instance.vendor if self.instance is not None else None,
        )
        vendor_is_being_selected = self.instance is None or "vendor" in attrs
        if vendor is not None and (
            vendor.organization_id != organization.pk
            or (vendor_is_being_selected and not vendor.is_active)
        ):
            raise serializers.ValidationError(
                {"vendor": "Select an active vendor in your organization."}
            )
        number = attrs.get(
            "commitment_number",
            self.instance.commitment_number if self.instance is not None else None,
        )
        if number:
            duplicates = ProjectCommitment.objects.for_org(organization).filter(
                project=project,
                commitment_number=number,
            )
            if self.instance is not None:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError(
                    {
                        "commitment_number": (
                            "Commitment number must be unique within the project."
                        )
                    }
                )
        return attrs


class CommitmentLineReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = CommitmentLine
        fields = [
            "id",
            "organization",
            "commitment",
            "project_cost_code",
            "line_number",
            "description",
            "quantity",
            "unit_cost",
            "amount",
            "notes",
            "is_active",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = fields


class CommitmentLineWriteSerializer(
    RejectProtectedFieldsMixin,
    serializers.ModelSerializer,
):
    rejected_request_fields = RejectProtectedFieldsMixin.rejected_request_fields | {
        "commitment",
        "amount",
        "is_active",
    }
    project_cost_code = serializers.PrimaryKeyRelatedField(
        queryset=ProjectCostCode.objects.none(),
        error_messages={
            "does_not_exist": (
                "Select an active project cost code for this project."
            ),
            "incorrect_type": "Enter a valid project cost-code identifier.",
        },
    )

    class Meta:
        model = CommitmentLine
        fields = [
            "project_cost_code",
            "line_number",
            "description",
            "quantity",
            "unit_cost",
            "notes",
        ]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        commitment = self.context.get("commitment")
        if commitment is None and self.instance is not None:
            commitment = self.instance.commitment
        if (
            organization is None
            or commitment is None
            or "project_cost_code" not in self.fields
        ):
            return
        self.fields["project_cost_code"].queryset = (
            ProjectCostCode.objects.for_org(organization)
            .filter(
                project=commitment.project,
                project__organization=organization,
                project__entity__organization=organization,
                phase__organization=organization,
                phase__project=F("project"),
                cost_code__organization=organization,
                is_active=True,
                cost_code__is_active=True,
            )
            .filter(
                Q(cost_code__parent__isnull=True)
                | Q(cost_code__parent__organization=organization)
            )
        )

    @property
    def commitment(self):
        commitment = self.context.get("commitment")
        if commitment is None and self.instance is not None:
            commitment = self.instance.commitment
        if commitment is None:
            raise serializers.ValidationError(
                {"detail": "Commitment context is required."}
            )
        return commitment

    def validate_description(self, value):
        return _normalize_required_text(value, label="Description")

    def validate_quantity(self, value):
        return _validate_finite_decimal(
            value,
            label="Quantity",
            minimum=Decimal("0.0001"),
        )

    def validate_unit_cost(self, value):
        return _validate_finite_decimal(
            value,
            label="Unit cost",
            minimum=Decimal("0.0000"),
        )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        organization = _organization_from_context(self)
        commitment = self.commitment
        project_cost_code = attrs.get(
            "project_cost_code",
            (
                self.instance.project_cost_code
                if self.instance is not None
                else None
            ),
        )
        if commitment.organization_id != organization.pk:
            raise serializers.ValidationError(
                {"commitment": "Commitment not found."}
            )
        assignment_is_being_selected = (
            self.instance is None or "project_cost_code" in attrs
        )
        if project_cost_code is not None and (
            project_cost_code.organization_id != organization.pk
            or project_cost_code.project_id != commitment.project_id
            or project_cost_code.phase.organization_id != organization.pk
            or project_cost_code.phase.project_id != commitment.project_id
            or project_cost_code.cost_code.organization_id != organization.pk
            or (
                assignment_is_being_selected
                and (
                    not project_cost_code.is_active
                    or not project_cost_code.cost_code.is_active
                )
            )
        ):
            raise serializers.ValidationError(
                {
                    "project_cost_code": (
                        "Select an active project cost code for this project."
                    )
                }
            )
        line_number = attrs.get(
            "line_number",
            self.instance.line_number if self.instance is not None else None,
        )
        if line_number is not None:
            duplicates = CommitmentLine.objects.for_org(organization).filter(
                commitment=commitment,
                line_number=line_number,
            )
            if self.instance is not None:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError(
                    {
                        "line_number": (
                            "Line number must be unique within the commitment."
                        )
                    }
                )
        return attrs


class CommitmentLineUpdateSerializer(CommitmentLineWriteSerializer):
    class Meta(CommitmentLineWriteSerializer.Meta):
        fields = [
            "project_cost_code",
            "line_number",
            "description",
            "quantity",
            "unit_cost",
            "notes",
        ]


class EmptyActionSerializer(
    RejectProtectedFieldsMixin,
    serializers.Serializer,
):
    pass


class CommitmentVoidSerializer(
    RejectProtectedFieldsMixin,
    serializers.Serializer,
):
    reason = serializers.CharField(
        max_length=2000,
        trim_whitespace=True,
        allow_blank=False,
    )


class CommitmentHistorySerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(
        source="actor.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "event_type",
            "object_type",
            "object_id",
            "description",
            "metadata",
            "actor_email",
            "occurred_at",
        ]
        read_only_fields = fields
