from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import Q
from rest_framework import serializers

from cost_control.models import (
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectCostCode,
)
from cost_control.services.foundation import (
    save_cost_code_record,
    save_foundation_record,
    validation_message_dict,
)
from cost_control.services.hierarchy import validate_cost_code_parent


def _normalize_code(value):
    normalized = str(value).strip().upper()
    if not normalized:
        raise serializers.ValidationError("Code is required.")
    return normalized


class FoundationReadSerializer(serializers.ModelSerializer):
    class Meta:
        read_only_fields = "__all__"


class EntityReadSerializer(FoundationReadSerializer):
    class Meta:
        model = Entity
        fields = [
            "id",
            "organization",
            "code",
            "legal_name",
            "display_name",
            "entity_type",
            "status",
            "external_id",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProjectReadSerializer(FoundationReadSerializer):
    class Meta:
        model = Project
        fields = [
            "id",
            "organization",
            "entity",
            "code",
            "name",
            "description",
            "project_type",
            "status",
            "currency",
            "timezone",
            "start_date",
            "target_completion_date",
            "external_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PhaseReadSerializer(FoundationReadSerializer):
    class Meta:
        model = Phase
        fields = [
            "id",
            "organization",
            "project",
            "code",
            "name",
            "description",
            "sort_order",
            "status",
            "start_date",
            "target_end_date",
            "actual_end_date",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class CostCodeReadSerializer(FoundationReadSerializer):
    class Meta:
        model = CostCode
        fields = [
            "id",
            "organization",
            "parent",
            "code",
            "name",
            "description",
            "sort_order",
            "is_active",
            "external_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProjectCostCodeReadSerializer(FoundationReadSerializer):
    class Meta:
        model = ProjectCostCode
        fields = [
            "id",
            "organization",
            "project",
            "phase",
            "cost_code",
            "project_alias",
            "description_override",
            "sort_order",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class FoundationWriteSerializer(serializers.ModelSerializer):
    """Base serializer that fails closed without authenticated org context."""

    persistence_service = staticmethod(save_foundation_record)
    integrity_error = {
        "detail": "A record with these identifying fields already exists."
    }

    @property
    def organization(self):
        organization = self.context.get("organization")
        if organization is None:
            raise serializers.ValidationError(
                {"detail": "Workspace context is required."}
            )
        return organization

    def _scoped_queryset(self, model):
        organization = self.context.get("organization")
        if organization is None:
            return model.objects.none()
        return model.objects.for_org(organization)

    def _persist(self, instance):
        try:
            return self.persistence_service(instance)
        except DjangoValidationError as error:
            details = validation_message_dict(error)
            if "__all__" in details:
                details["detail"] = details.pop("__all__")
            raise serializers.ValidationError(details) from None
        except IntegrityError:
            raise serializers.ValidationError(self.integrity_error) from None

    def create(self, validated_data):
        instance = self.Meta.model(
            organization=self.organization,
            **validated_data,
        )
        return self._persist(instance)

    def update(self, instance, validated_data):
        for field_name, value in validated_data.items():
            setattr(instance, field_name, value)
        return self._persist(instance)


class EntityWriteSerializer(FoundationWriteSerializer):
    integrity_error = {
        "code": "Entity code must be unique within your organization."
    }

    class Meta:
        model = Entity
        fields = [
            "code",
            "legal_name",
            "display_name",
            "entity_type",
            "external_id",
            "notes",
        ]
        validators = []

    def validate_code(self, value):
        return _normalize_code(value)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        code = attrs.get(
            "code",
            self.instance.code if self.instance else None,
        )
        duplicate = Entity.objects.for_org(self.organization).filter(
            code=code,
        )
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise serializers.ValidationError(
                {
                    "code": (
                        "Entity code must be unique within your organization."
                    )
                }
            )
        return attrs


class ProjectWriteSerializer(FoundationWriteSerializer):
    entity = serializers.PrimaryKeyRelatedField(
        queryset=Entity.objects.none(),
        error_messages={
            "does_not_exist": "Select an entity in your organization.",
            "incorrect_type": "Enter a valid entity identifier.",
        },
    )
    integrity_error = {
        "code": "Project code must be unique within your organization."
    }

    class Meta:
        model = Project
        fields = [
            "entity",
            "code",
            "name",
            "description",
            "project_type",
            "currency",
            "timezone",
            "start_date",
            "target_completion_date",
            "external_id",
        ]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        if organization is not None:
            self.fields["entity"].queryset = (
                Entity.objects.for_org(organization)
            )

    def validate_code(self, value):
        return _normalize_code(value)

    def validate_currency(self, value):
        normalized = str(value).strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise serializers.ValidationError(
                "Use a three-letter currency code."
            )
        return normalized

    def validate(self, attrs):
        attrs = super().validate(attrs)
        entity = attrs.get(
            "entity",
            self.instance.entity if self.instance else None,
        )
        if entity and entity.organization_id != self.organization.pk:
            raise serializers.ValidationError(
                {"entity": "Select an entity in your organization."}
            )
        code = attrs.get(
            "code",
            self.instance.code if self.instance else None,
        )
        duplicate = Project.objects.for_org(self.organization).filter(
            code=code,
        )
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise serializers.ValidationError(
                {
                    "code": (
                        "Project code must be unique within your organization."
                    )
                }
            )
        return attrs


class PhaseWriteSerializer(FoundationWriteSerializer):
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.none(),
        error_messages={
            "does_not_exist": "Select a project in your organization.",
            "incorrect_type": "Enter a valid project identifier.",
        },
    )
    integrity_error = {
        "code": "Phase code must be unique within the selected project."
    }

    class Meta:
        model = Phase
        fields = [
            "project",
            "code",
            "name",
            "description",
            "sort_order",
            "start_date",
            "target_end_date",
            "actual_end_date",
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

    def validate_code(self, value):
        return _normalize_code(value)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        project = attrs.get(
            "project",
            self.instance.project if self.instance else None,
        )
        if project and project.organization_id != self.organization.pk:
            raise serializers.ValidationError(
                {"project": "Select a project in your organization."}
            )
        code = attrs.get(
            "code",
            self.instance.code if self.instance else None,
        )
        if project and code:
            duplicate = Phase.objects.for_org(self.organization).filter(
                project=project,
                code=code,
            )
            if self.instance:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                raise serializers.ValidationError(
                    {
                        "code": (
                            "Phase code must be unique within the selected "
                            "project."
                        )
                    }
                )
        return attrs


class CostCodeWriteSerializer(FoundationWriteSerializer):
    persistence_service = staticmethod(save_cost_code_record)
    parent = serializers.PrimaryKeyRelatedField(
        queryset=CostCode.objects.none(),
        required=False,
        allow_null=True,
        error_messages={
            "does_not_exist": "Select a parent cost code in your organization.",
            "incorrect_type": "Enter a valid parent cost-code identifier.",
        },
    )
    integrity_error = {
        "code": "Cost-code code must be unique within your organization."
    }

    class Meta:
        model = CostCode
        fields = [
            "parent",
            "code",
            "name",
            "description",
            "sort_order",
            "external_id",
        ]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        if organization is not None:
            self.fields["parent"].queryset = (
                CostCode.objects.for_org(organization)
            )

    def validate_code(self, value):
        return _normalize_code(value)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        parent = attrs.get(
            "parent",
            self.instance.parent if self.instance else None,
        )
        candidate = self.instance or CostCode(
            organization=self.organization,
        )
        try:
            validate_cost_code_parent(
                instance=candidate,
                parent=parent,
                organization=self.organization,
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                validation_message_dict(error)
            ) from None

        code = attrs.get(
            "code",
            self.instance.code if self.instance else None,
        )
        duplicate = CostCode.objects.for_org(self.organization).filter(
            code=code,
        )
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise serializers.ValidationError(
                {
                    "code": (
                        "Cost-code code must be unique within your "
                        "organization."
                    )
                }
            )
        return attrs


class ProjectCostCodeWriteSerializer(FoundationWriteSerializer):
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.none(),
        error_messages={
            "does_not_exist": "Select a project in your organization.",
            "incorrect_type": "Enter a valid project identifier.",
        },
    )
    phase = serializers.PrimaryKeyRelatedField(
        queryset=Phase.objects.none(),
        error_messages={
            "does_not_exist": "Select a phase in your organization.",
            "incorrect_type": "Enter a valid phase identifier.",
        },
    )
    cost_code = serializers.PrimaryKeyRelatedField(
        queryset=CostCode.objects.none(),
        error_messages={
            "does_not_exist": "Select a cost code in your organization.",
            "incorrect_type": "Enter a valid cost-code identifier.",
        },
    )
    integrity_error = {
        "cost_code": (
            "This cost code is already assigned to the selected project phase."
        )
    }

    class Meta:
        model = ProjectCostCode
        fields = [
            "project",
            "phase",
            "cost_code",
            "project_alias",
            "description_override",
            "sort_order",
        ]
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        if organization is None:
            return
        self.fields["project"].queryset = (
            Project.objects.for_org(organization)
            .filter(entity__organization=organization)
        )
        self.fields["phase"].queryset = (
            Phase.objects.for_org(organization)
            .filter(project__organization=organization)
        )
        self.fields["cost_code"].queryset = (
            CostCode.objects.for_org(organization)
            .filter(
                Q(parent__isnull=True)
                | Q(parent__organization=organization)
            )
        )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        project = attrs.get(
            "project",
            self.instance.project if self.instance else None,
        )
        phase = attrs.get(
            "phase",
            self.instance.phase if self.instance else None,
        )
        cost_code = attrs.get(
            "cost_code",
            self.instance.cost_code if self.instance else None,
        )
        if project and project.organization_id != self.organization.pk:
            raise serializers.ValidationError(
                {"project": "Select a project in your organization."}
            )
        if phase and phase.organization_id != self.organization.pk:
            raise serializers.ValidationError(
                {"phase": "Select a phase in your organization."}
            )
        if cost_code and cost_code.organization_id != self.organization.pk:
            raise serializers.ValidationError(
                {"cost_code": "Select a cost code in your organization."}
            )
        if project and phase and phase.project_id != project.pk:
            raise serializers.ValidationError(
                {"phase": "Phase must belong to the selected project."}
            )
        if project and phase and cost_code:
            duplicate = ProjectCostCode.objects.for_org(
                self.organization
            ).filter(
                project=project,
                phase=phase,
                cost_code=cost_code,
            )
            if self.instance:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                raise serializers.ValidationError(self.integrity_error)
        return attrs


class PhaseReorderSerializer(serializers.Serializer):
    project = serializers.UUIDField()
    ordered_phase_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
    )
