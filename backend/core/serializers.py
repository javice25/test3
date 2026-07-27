from decimal import Decimal

from django.contrib.auth import password_validation
from django.db import transaction
from rest_framework import serializers

from .models import (
    Approval,
    AuditEvent,
    Invitation,
    Membership,
    Opportunity,
    Organization,
    Parcel,
    StageRecord,
    User,
)
from .approval_services import (
    latest_stage_approval,
    stage_approval_state,
    stage_requires_approval,
)

US_STATE_CODES = {
    "AL",
    "AK",
    "AZ",
    "AR",
    "CA",
    "CO",
    "CT",
    "DE",
    "FL",
    "GA",
    "HI",
    "ID",
    "IL",
    "IN",
    "IA",
    "KS",
    "KY",
    "LA",
    "ME",
    "MD",
    "MA",
    "MI",
    "MN",
    "MS",
    "MO",
    "MT",
    "NE",
    "NV",
    "NH",
    "NJ",
    "NM",
    "NY",
    "NC",
    "ND",
    "OH",
    "OK",
    "OR",
    "PA",
    "RI",
    "SC",
    "SD",
    "TN",
    "TX",
    "UT",
    "VT",
    "VA",
    "WA",
    "WV",
    "WI",
    "WY",
    "DC",
}


class UserSerializer(serializers.ModelSerializer):
    email_verified = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "email_verified",
        ]


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(
        write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate_email(self, value):
        value = User.objects.normalize_email(value).lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "An account with this email address already exists."
            )
        return value

    def validate(self, attrs):
        candidate = User(
            email=attrs["email"],
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        password_validation.validate_password(attrs["password"], candidate)
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "created_at", "updated_at"]
        read_only_fields = ["id", "slug", "created_at", "updated_at"]


class MembershipSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "user", "role", "role_label", "created_at", "updated_at"]
        read_only_fields = [
            "id",
            "user",
            "role_label",
            "created_at",
            "updated_at",
        ]

    def validate_role(self, value):
        if value == Membership.Role.OWNER:
            raise serializers.ValidationError(
                "Ownership transfer is not available in Phase 1."
            )
        return value


class InvitationSerializer(serializers.ModelSerializer):
    status = serializers.CharField(read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    invited_by_email = serializers.EmailField(
        source="invited_by.email", read_only=True, allow_null=True
    )

    class Meta:
        model = Invitation
        fields = [
            "id",
            "email",
            "role",
            "role_label",
            "status",
            "invited_by_email",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "role_label",
            "status",
            "invited_by_email",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "created_at",
        ]

    def validate_email(self, value):
        value = User.objects.normalize_email(value).lower()
        organization = self.context["organization"]
        if Membership.objects.filter(
            organization=organization, user__email__iexact=value
        ).exists():
            raise serializers.ValidationError(
                "This person is already a workspace member."
            )
        if Invitation.objects.filter(
            organization=organization,
            email__iexact=value,
            accepted_at__isnull=True,
            revoked_at__isnull=True,
        ).exists():
            raise serializers.ValidationError(
                "A pending invitation already exists for this email."
            )
        return value

    def validate_role(self, value):
        if value not in {
            Membership.Role.TEAM_MEMBER,
            Membership.Role.VIEWER,
        }:
            raise serializers.ValidationError(
                "Invitations may grant Team Member or Viewer access."
            )
        return value


class ParcelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Parcel
        fields = [
            "id",
            "address_line1",
            "address_line2",
            "city",
            "state",
            "postal_code",
            "county",
            "parcel_number",
            "country",
            "lot_size_acres",
            "asking_price",
            "latitude",
            "longitude",
            "zoning_code",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "country", "created_at", "updated_at"]

    def validate_state(self, value):
        value = value.strip().upper()
        if value not in US_STATE_CODES:
            raise serializers.ValidationError(
                "Enter a valid two-letter United States state abbreviation."
            )
        return value

    def validate_postal_code(self, value):
        value = value.strip()
        if not (
            len(value) == 5 and value.isdigit()
            or len(value) == 10
            and value[:5].isdigit()
            and value[5] == "-"
            and value[6:].isdigit()
        ):
            raise serializers.ValidationError(
                "Enter a five-digit ZIP code or ZIP+4."
            )
        return value

    def validate_lot_size_acres(self, value):
        if value is not None and value <= Decimal("0"):
            raise serializers.ValidationError("Lot size must be greater than zero.")
        return value

    def validate_asking_price(self, value):
        if value is not None and value < Decimal("0"):
            raise serializers.ValidationError("Asking price cannot be negative.")
        return value

    def validate_latitude(self, value):
        if value is not None and not Decimal("-90") <= value <= Decimal("90"):
            raise serializers.ValidationError("Latitude must be between -90 and 90.")
        return value

    def validate_longitude(self, value):
        if value is not None and not Decimal("-180") <= value <= Decimal("180"):
            raise serializers.ValidationError(
                "Longitude must be between -180 and 180."
            )
        return value


class ApprovalSerializer(serializers.ModelSerializer):
    approval_state = serializers.CharField(
        source="effective_state",
        read_only=True,
    )
    requested_by_email = serializers.EmailField(
        source="requested_by.email",
        read_only=True,
        allow_null=True,
    )
    decided_by_email = serializers.EmailField(
        source="decided_by.email",
        read_only=True,
        allow_null=True,
    )
    staled_by_email = serializers.EmailField(
        source="staled_by.email",
        read_only=True,
        allow_null=True,
    )
    is_self_approval = serializers.SerializerMethodField()

    class Meta:
        model = Approval
        fields = [
            "id",
            "attempt",
            "status",
            "approval_state",
            "requested_by_email",
            "requested_at",
            "decided_by_email",
            "decided_at",
            "comment",
            "is_self_approval",
            "self_approval_confirmed",
            "stale_at",
            "staled_by_email",
            "stale_reason",
        ]
        read_only_fields = fields

    def get_is_self_approval(self, instance):
        return bool(
            instance.status == Approval.Status.APPROVED
            and instance.requested_by_id
            and instance.requested_by_id == instance.decided_by_id
        )


class ApprovalApproveSerializer(serializers.Serializer):
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )
    confirm_self_approval = serializers.BooleanField(default=False)


class ApprovalRejectSerializer(serializers.Serializer):
    comment = serializers.CharField(
        allow_blank=False,
        max_length=2000,
        trim_whitespace=True,
    )

    def validate_comment(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A rejection comment is required.")
        return value


class StageRecordSerializer(serializers.ModelSerializer):
    requires_approval = serializers.SerializerMethodField()
    approval_state = serializers.SerializerMethodField()
    approval = serializers.SerializerMethodField()
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = StageRecord
        fields = [
            "id",
            "sequence",
            "key",
            "name",
            "status",
            "data",
            "reached_at",
            "completed_at",
            "updated_at",
            "requires_approval",
            "approval_state",
            "approval",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_requires_approval(self, instance):
        return stage_requires_approval(instance)

    def get_approval_state(self, instance):
        return stage_approval_state(instance)

    def get_approval(self, instance):
        approval = latest_stage_approval(instance)
        if not approval:
            return None
        return ApprovalSerializer(approval).data

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if membership.role == Membership.Role.VIEWER:
            return []
        if (
            instance.opportunity.status != Opportunity.Status.ACTIVE
            or instance.status != StageRecord.Status.CURRENT
            or instance.sequence != instance.opportunity.current_stage
        ):
            return []

        state = stage_approval_state(instance)
        if state == "not_required":
            return ["edit", "advance"]
        if state in {"editing", "rejected", "stale"}:
            return ["edit", "submit"]
        if state == "approved":
            return ["edit", "advance"]
        if state == "requested" and membership.role == Membership.Role.OWNER:
            return ["approve", "reject"]
        return []


class OpportunitySerializer(serializers.ModelSerializer):
    parcel = ParcelSerializer()
    stages = StageRecordSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(
        source="created_by.email", read_only=True, allow_null=True
    )

    class Meta:
        model = Opportunity
        fields = [
            "id",
            "name",
            "description",
            "status",
            "current_stage",
            "parcel",
            "stages",
            "created_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "current_stage",
            "stages",
            "created_by_email",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        if not self.instance and "parcel" not in attrs:
            raise serializers.ValidationError(
                {"parcel": "Parcel information is required."}
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        parcel_data = validated_data.pop("parcel")
        request = self.context["request"]
        membership = request.user.membership
        opportunity = Opportunity.objects.create(
            organization=membership.organization,
            created_by=request.user,
            **validated_data,
        )
        Parcel.objects.create(opportunity=opportunity, **parcel_data)
        return opportunity

    @transaction.atomic
    def update(self, instance, validated_data):
        parcel_data = validated_data.pop("parcel", None)
        for attribute, value in validated_data.items():
            setattr(instance, attribute, value)
        instance.save()
        if parcel_data is not None:
            parcel = instance.parcel
            for attribute, value in parcel_data.items():
                setattr(parcel, attribute, value)
            parcel.save()
        return instance


class AuditEventSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(
        source="actor.email", read_only=True, allow_null=True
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
