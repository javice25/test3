import re
from datetime import timezone as datetime_timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import password_validation
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from rest_framework import serializers

from .models import (
    AIAnalysis,
    Acquisition,
    AcquisitionChecklistItem,
    AcquisitionContact,
    AcquisitionGateApproval,
    Approval,
    AuditEvent,
    Comment,
    Document,
    ExportRecord,
    FinancialScenario,
    Invitation,
    Job,
    Membership,
    Notification,
    Opportunity,
    OpportunityAssignment,
    Organization,
    Parcel,
    StageRecord,
    Task,
    UNAVAILABLE_STAGE_KEYS,
    User,
)
from .financial_services import (
    COMMON_INPUT_FIELDS,
    INPUT_FIELDS,
    MAX_AMORTIZATION_MONTHS,
    MAX_CAP_RATE,
    MAX_INTEREST_RATE,
    MAX_MONEY,
    MAX_PERCENTAGE,
    MAX_UNITS,
    OUTPUT_FIELDS,
    RENT_INPUT_FIELDS,
    SELL_INPUT_FIELDS,
    allowed_financial_scenario_actions,
    apply_scenario_calculation,
    calculate_financial_scenario,
    finance_stage_has_effective_scenario_approval,
    finance_work_is_authorized,
    scenario_input_values,
)
from .approval_services import (
    ai_analysis_stage_has_effective_approval,
    latest_stage_approval,
    selected_completed_ai_analysis,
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
    preclosing_finance_approved_by_email = serializers.EmailField(
        source="preclosing_finance_approved_by.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slug",
            "timezone_name",
            "allow_preclosing_finance",
            "preclosing_finance_approved_by_email",
            "preclosing_finance_approved_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "slug",
            "allow_preclosing_finance",
            "preclosing_finance_approved_by_email",
            "preclosing_finance_approved_at",
            "created_at",
            "updated_at",
        ]


class MembershipSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)

    class Meta:
        model = Membership
        fields = [
            "id",
            "user",
            "role",
            "role_label",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "role_label",
            "is_active",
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
            "name",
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
        extra_kwargs = {
            "name": {"required": False},
        }

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Parcel name is required.")
        return value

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
    ai_analysis_id = serializers.UUIDField(
        source="ai_analysis.id",
        read_only=True,
        allow_null=True,
    )
    ai_analysis_version = serializers.IntegerField(
        source="ai_analysis.version",
        read_only=True,
        allow_null=True,
    )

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
            "direct_owner_decision",
            "material_snapshot",
            "ai_analysis_id",
            "ai_analysis_version",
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


class AcquisitionContactSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    updated_by_email = serializers.EmailField(
        source="updated_by.email",
        read_only=True,
    )

    class Meta:
        model = AcquisitionContact
        fields = [
            "id",
            "role",
            "role_label",
            "name",
            "company",
            "email",
            "phone",
            "notes",
            "updated_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AcquisitionContactUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=200,
        trim_whitespace=True,
    )
    company = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=200,
        trim_whitespace=True,
    )
    email = serializers.EmailField(
        required=False,
        allow_blank=True,
        max_length=254,
    )
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=50,
        trim_whitespace=True,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        trim_whitespace=True,
    )


class AcquisitionChecklistItemSerializer(serializers.ModelSerializer):
    item_type_label = serializers.CharField(
        source="get_item_type_display",
        read_only=True,
    )
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    completed_by_email = serializers.EmailField(
        source="completed_by.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = AcquisitionChecklistItem
        fields = [
            "id",
            "item_type",
            "item_type_label",
            "status",
            "status_label",
            "notes",
            "completed_by_email",
            "completed_at",
            "updated_at",
        ]
        read_only_fields = fields


class AcquisitionChecklistUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=AcquisitionChecklistItem.Status.choices,
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        trim_whitespace=True,
    )


class AcquisitionGateApprovalSerializer(serializers.ModelSerializer):
    gate_label = serializers.CharField(source="get_gate_display", read_only=True)
    approval_state = serializers.CharField(
        source="effective_state",
        read_only=True,
    )
    requested_by_email = serializers.EmailField(
        source="requested_by.email",
        read_only=True,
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
        model = AcquisitionGateApproval
        fields = [
            "id",
            "gate",
            "gate_label",
            "attempt",
            "status",
            "approval_state",
            "requested_by_email",
            "requested_at",
            "request_comment",
            "material_snapshot",
            "decided_by_email",
            "decided_at",
            "comment",
            "is_self_approval",
            "self_approval_confirmed",
            "direct_owner_decision",
            "stale_at",
            "staled_by_email",
            "stale_reason",
        ]
        read_only_fields = fields

    def get_is_self_approval(self, instance):
        return bool(
            instance.status == AcquisitionGateApproval.Status.APPROVED
            and instance.requested_by_id == instance.decided_by_id
        )


class AcquisitionCreateSerializer(serializers.Serializer):
    opportunity = serializers.UUIDField()


class AcquisitionGateSubmitSerializer(serializers.Serializer):
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
        trim_whitespace=True,
    )


class AcquisitionGateDecisionSerializer(serializers.Serializer):
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
        trim_whitespace=True,
    )
    confirm_self_approval = serializers.BooleanField(default=False)


class PreclosingFinancePolicySerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


ACQUISITION_MONEY_FIELDS = (
    "initial_offer_amount",
    "accepted_purchase_price",
    "earnest_money_deposit",
    "option_extension_fees",
)
ACQUISITION_DATE_FIELDS = (
    "loi_date",
    "contract_execution_date",
    "earnest_money_due_date",
    "due_diligence_deadline",
    "financing_deadline",
    "entitlement_deadline",
    "scheduled_closing_date",
    "actual_closing_date",
)


class AcquisitionUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Acquisition
        fields = [
            "status",
            *ACQUISITION_MONEY_FIELDS,
            "financing_contingency",
            "inspection_contingency",
            "entitlement_contingency",
            "notes",
            "special_terms",
            *ACQUISITION_DATE_FIELDS,
        ]
        extra_kwargs = {
            "notes": {"required": False, "allow_blank": True},
            "special_terms": {"required": False, "allow_blank": True},
        }

    def validate(self, attrs):
        values = {
            field: attrs.get(field, getattr(self.instance, field, None))
            for field in ACQUISITION_DATE_FIELDS
        }
        loi_date = values["loi_date"]
        contract_date = values["contract_execution_date"]
        if loi_date and contract_date and loi_date > contract_date:
            raise serializers.ValidationError(
                {"contract_execution_date": "Contract execution cannot precede the LOI."}
            )
        if contract_date:
            for field in (
                "earnest_money_due_date",
                "due_diligence_deadline",
                "financing_deadline",
                "entitlement_deadline",
                "scheduled_closing_date",
                "actual_closing_date",
            ):
                if values[field] and values[field] < contract_date:
                    raise serializers.ValidationError(
                        {
                            field: (
                                "This date cannot precede contract execution."
                            )
                        }
                    )
        scheduled = values["scheduled_closing_date"]
        if scheduled:
            for field in (
                "due_diligence_deadline",
                "financing_deadline",
                "entitlement_deadline",
            ):
                if values[field] and values[field] > scheduled:
                    raise serializers.ValidationError(
                        {
                            field: (
                                "This deadline cannot be after scheduled closing."
                            )
                        }
                    )
        return attrs

    def validate_initial_offer_amount(self, value):
        return self._validate_money(value)

    def validate_accepted_purchase_price(self, value):
        return self._validate_money(value)

    def validate_earnest_money_deposit(self, value):
        return self._validate_money(value)

    def validate_option_extension_fees(self, value):
        return self._validate_money(value)

    def _validate_money(self, value):
        if value is not None and value < Decimal("0"):
            raise serializers.ValidationError("Amount cannot be negative.")
        return value


class AcquisitionSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    opportunity_id = serializers.UUIDField(
        source="opportunity.id",
        read_only=True,
    )
    stage_record_id = serializers.UUIDField(
        source="stage_record.id",
        read_only=True,
    )
    internal_owner = MembershipSerializer(
        source="opportunity.owner",
        read_only=True,
        allow_null=True,
    )
    contacts = AcquisitionContactSerializer(many=True, read_only=True)
    checklist = AcquisitionChecklistItemSerializer(
        source="checklist_items",
        many=True,
        read_only=True,
    )
    gates = serializers.SerializerMethodField()
    connected_records = serializers.SerializerMethodField()
    critical_deadlines = serializers.SerializerMethodField()
    recent_activity = serializers.SerializerMethodField()
    preclosing_finance_policy = serializers.SerializerMethodField()
    allowed_actions = serializers.SerializerMethodField()
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
    )
    updated_by_email = serializers.EmailField(
        source="updated_by.email",
        read_only=True,
    )

    class Meta:
        model = Acquisition
        fields = [
            "id",
            "opportunity_id",
            "stage_record_id",
            "status",
            "status_label",
            *ACQUISITION_MONEY_FIELDS,
            "financing_contingency",
            "inspection_contingency",
            "entitlement_contingency",
            "notes",
            "special_terms",
            *ACQUISITION_DATE_FIELDS,
            "internal_owner",
            "contacts",
            "checklist",
            "gates",
            "connected_records",
            "critical_deadlines",
            "recent_activity",
            "preclosing_finance_policy",
            "allowed_actions",
            "created_by_email",
            "updated_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_gates(self, instance):
        from .acquisition_services import (
            acquisition_gate_digest,
            latest_acquisition_gate,
        )

        request = self.context.get("request")
        role = None
        if request and request.user.is_authenticated:
            try:
                role = request.user.membership.role
            except Membership.DoesNotExist:
                pass
        is_mutable = (
            role != Membership.Role.VIEWER
            and instance.opportunity.status == Opportunity.Status.ACTIVE
            and instance.opportunity.current_stage == 3
            and instance.stage_record.status == StageRecord.Status.CURRENT
            and instance.status
            not in {
                Acquisition.Status.ACQUIRED,
                Acquisition.Status.TERMINATED,
            }
        )
        result = []
        for gate, label in AcquisitionGateApproval.Gate.choices:
            approval = latest_acquisition_gate(instance, gate)
            state = approval.effective_state if approval else "editing"
            if (
                approval
                and state == "approved"
                and approval.material_digest
                != acquisition_gate_digest(instance, gate)
            ):
                state = "stale"
            actions = []
            if is_mutable:
                if state in {"editing", "rejected", "stale"}:
                    actions = [
                        "approve"
                        if role == Membership.Role.OWNER
                        else "submit"
                    ]
                elif state == "requested" and role == Membership.Role.OWNER:
                    actions = ["approve", "reject"]
            result.append(
                {
                    "gate": gate,
                    "label": label,
                    "state": state,
                    "allowed_actions": actions,
                    "approval": (
                        AcquisitionGateApprovalSerializer(approval).data
                        if approval
                        else None
                    ),
                }
            )
        return result

    def get_connected_records(self, instance):
        stage = instance.stage_record
        stage_tasks = Task.objects.filter(
            organization=instance.organization,
            opportunity=instance.opportunity,
            stage_record=stage,
        )
        return {
            "documents": Document.objects.filter(
                organization=instance.organization,
                opportunity=instance.opportunity,
                stage_record=stage,
                is_current=True,
                archived_at__isnull=True,
            ).count(),
            "tasks": stage_tasks.count(),
            "open_tasks": stage_tasks.exclude(
                status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED]
            ).count(),
            "comments": Comment.objects.filter(
                organization=instance.organization,
            )
            .filter(
                models.Q(opportunity=instance.opportunity)
                | models.Q(task__in=stage_tasks)
            )
            .count(),
        }

    def get_critical_deadlines(self, instance):
        today = timezone.localdate()
        labels = {
            "earnest_money_due_date": "Earnest money due",
            "due_diligence_deadline": "Due diligence",
            "financing_deadline": "Financing",
            "entitlement_deadline": "Entitlement",
            "scheduled_closing_date": "Scheduled closing",
        }
        return [
            {
                "field": field,
                "label": label,
                "date": value.isoformat(),
                "is_overdue": (
                    value < today
                    and instance.status
                    not in {
                        Acquisition.Status.ACQUIRED,
                        Acquisition.Status.TERMINATED,
                    }
                ),
            }
            for field, label in labels.items()
            if (value := getattr(instance, field))
        ]

    def get_recent_activity(self, instance):
        events = AuditEvent.objects.filter(
            organization=instance.organization,
            event_type__startswith="acquisition.",
            metadata__opportunity_id=str(instance.opportunity_id),
        ).select_related("actor")[:12]
        return [
            {
                "id": str(event.pk),
                "event_type": event.event_type,
                "description": event.description,
                "actor_email": event.actor.email if event.actor else None,
                "occurred_at": event.occurred_at.isoformat(),
            }
            for event in events
        ]

    def get_preclosing_finance_policy(self, instance):
        organization = instance.organization
        return {
            "enabled": organization.allow_preclosing_finance,
            "approved_by_email": (
                organization.preclosing_finance_approved_by.email
                if organization.preclosing_finance_approved_by_id
                else None
            ),
            "approved_at": (
                organization.preclosing_finance_approved_at.isoformat()
                if organization.preclosing_finance_approved_at
                else None
            ),
        }

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if (
            membership.role == Membership.Role.VIEWER
            or instance.opportunity.status != Opportunity.Status.ACTIVE
            or instance.opportunity.current_stage != 3
            or instance.stage_record.status != StageRecord.Status.CURRENT
        ):
            return []
        actions = []
        if instance.status not in {
            Acquisition.Status.ACQUIRED,
            Acquisition.Status.TERMINATED,
        }:
            actions.extend(["edit", "update_contacts", "update_checklist"])
        if instance.status == Acquisition.Status.ACQUIRED:
            actions.append("advance")
        if membership.role == Membership.Role.OWNER:
            actions.append("manage_preclosing_finance_policy")
        return actions


class StageRecordSerializer(serializers.ModelSerializer):
    requires_approval = serializers.SerializerMethodField()
    approval_state = serializers.SerializerMethodField()
    approval = serializers.SerializerMethodField()
    allowed_actions = serializers.SerializerMethodField()
    availability = serializers.SerializerMethodField()
    availability_message = serializers.SerializerMethodField()
    decision_snapshot = serializers.SerializerMethodField()
    early_access = serializers.SerializerMethodField()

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
            "availability",
            "availability_message",
            "decision_snapshot",
            "early_access",
        ]
        read_only_fields = fields

    def get_requires_approval(self, instance):
        return stage_requires_approval(instance)

    def get_availability(self, instance):
        return (
            "planned"
            if instance.key in UNAVAILABLE_STAGE_KEYS
            else "available"
        )

    def get_availability_message(self, instance):
        if instance.key not in UNAVAILABLE_STAGE_KEYS:
            return ""
        return (
            f"{instance.name} is planned and is not yet available in the "
            "paid beta. BuildSight will not allow this opportunity to "
            "advance through an empty placeholder."
        )

    def get_early_access(self, instance):
        return bool(
            instance.key == "finance_project"
            and instance.opportunity.current_stage != 5
            and finance_work_is_authorized(instance.opportunity)
        )

    def get_decision_snapshot(self, instance):
        if instance.key not in {"analyze_with_ai", "finance_project"}:
            return None
        from .approval_services import approval_material_snapshot

        return approval_material_snapshot(instance.opportunity, instance)

    def get_approval_state(self, instance):
        state = stage_approval_state(instance)
        if (
            instance.key == "analyze_with_ai"
            and state == "approved"
            and not ai_analysis_stage_has_effective_approval(instance)
        ):
            return "editing"
        if (
            instance.key == "finance_project"
            and state == "approved"
            and not finance_stage_has_effective_scenario_approval(instance)
        ):
            return "editing"
        return state

    def get_approval(self, instance):
        if instance.key == "acquire_land":
            return None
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
            instance.key == "finance_project"
            and instance.opportunity.current_stage != 5
            and finance_work_is_authorized(instance.opportunity)
        ):
            return ["edit"]
        if (
            instance.opportunity.status != Opportunity.Status.ACTIVE
            or instance.status != StageRecord.Status.CURRENT
            or instance.sequence != instance.opportunity.current_stage
        ):
            return []

        if instance.key in UNAVAILABLE_STAGE_KEYS:
            return []

        if instance.key == "acquire_land":
            try:
                acquisition = instance.opportunity.acquisition
            except Acquisition.DoesNotExist:
                return ["edit"]
            actions = []
            if acquisition.status not in {
                Acquisition.Status.ACQUIRED,
                Acquisition.Status.TERMINATED,
            }:
                actions.append("edit")
            if acquisition.status == Acquisition.Status.ACQUIRED:
                actions.append("advance")
            return actions

        state = stage_approval_state(instance)
        if instance.key == "analyze_with_ai":
            if ai_analysis_stage_has_effective_approval(instance):
                return ["edit", "advance"]
            if state == "requested":
                if membership.role == Membership.Role.OWNER:
                    return ["approve", "reject"]
                return []
            latest = latest_stage_approval(instance)
            if (
                state == "stale"
                and latest
                and latest.status == Approval.Status.REQUESTED
            ):
                return (
                    ["edit", "submit"]
                    if membership.role == Membership.Role.TEAM_MEMBER
                    else ["edit"]
                )
            actions = ["edit"]
            analysis = selected_completed_ai_analysis(instance.opportunity)
            if (
                state in {"editing", "rejected", "stale"}
                and analysis
                and analysis.review_status != AIAnalysis.ReviewStatus.STALE
            ):
                actions.append(
                    "approve"
                    if membership.role == Membership.Role.OWNER
                    else "submit"
                )
            return actions
        if instance.key == "finance_project":
            if finance_stage_has_effective_scenario_approval(instance):
                return ["edit", "advance"]
            if state == "approved":
                return ["edit"]
            if state in {"editing", "rejected", "stale"}:
                return ["edit"]
            return []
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
    stages = serializers.SerializerMethodField()
    owner = serializers.PrimaryKeyRelatedField(
        queryset=Membership.objects.none(),
        required=False,
        allow_null=True,
    )
    assigned_members = serializers.PrimaryKeyRelatedField(
        queryset=Membership.objects.none(),
        many=True,
        required=False,
    )
    owner_details = MembershipSerializer(
        source="owner",
        read_only=True,
        allow_null=True,
    )
    assigned_member_details = MembershipSerializer(
        source="assigned_members",
        many=True,
        read_only=True,
    )
    created_by_email = serializers.EmailField(
        source="created_by.email", read_only=True, allow_null=True
    )

    class Meta:
        model = Opportunity
        fields = [
            "id",
            "code",
            "name",
            "description",
            "status",
            "current_stage",
            "target_date",
            "owner",
            "owner_details",
            "assigned_members",
            "assigned_member_details",
            "selected_ai_analysis",
            "selected_financial_scenario",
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
            "selected_ai_analysis",
            "selected_financial_scenario",
            "stages",
            "owner_details",
            "assigned_member_details",
            "created_by_email",
            "created_at",
            "updated_at",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return
        try:
            organization = request.user.membership.organization
        except Membership.DoesNotExist:
            return
        active_memberships = Membership.objects.filter(
            organization=organization,
            user__is_active=True,
        ).select_related("user")
        self.fields["owner"].queryset = active_memberships
        self.fields["assigned_members"].child_relation.queryset = (
            active_memberships
        )

    def validate_code(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("Opportunity code is required.")
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            try:
                organization = request.user.membership.organization
            except Membership.DoesNotExist:
                organization = None
            if organization:
                duplicate = Opportunity.objects.filter(
                    organization=organization,
                    code=value,
                )
                if self.instance:
                    duplicate = duplicate.exclude(pk=self.instance.pk)
                if duplicate.exists():
                    raise serializers.ValidationError(
                        "Opportunity code is already in use."
                    )
        return value

    def get_stages(self, instance):
        stages = [
            stage
            for stage in instance.stages.all()
            if not stage.is_legacy
        ]
        stages.sort(key=lambda item: item.sequence)
        return StageRecordSerializer(
            stages,
            many=True,
            context=self.context,
        ).data

    def validate_assigned_members(self, value):
        unique_memberships = []
        seen_ids = set()
        for membership in value:
            if membership.pk in seen_ids:
                continue
            seen_ids.add(membership.pk)
            unique_memberships.append(membership)
        return unique_memberships

    def validate(self, attrs):
        if not self.instance and "parcel" not in attrs:
            raise serializers.ValidationError(
                {"parcel": "Parcel information is required."}
            )
        return attrs

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        owner = instance.owner if instance.owner_id else None
        if owner and owner.organization_id != instance.organization_id:
            representation["owner"] = None
            representation["owner_details"] = None
        selected_analysis = (
            instance.selected_ai_analysis
            if instance.selected_ai_analysis_id
            else None
        )
        if selected_analysis and (
            selected_analysis.organization_id != instance.organization_id
            or selected_analysis.opportunity_id != instance.id
        ):
            representation["selected_ai_analysis"] = None
        selected_scenario = (
            instance.selected_financial_scenario
            if instance.selected_financial_scenario_id
            else None
        )
        if selected_scenario and (
            selected_scenario.organization_id != instance.organization_id
            or selected_scenario.opportunity_id != instance.id
        ):
            representation["selected_financial_scenario"] = None

        assigned_members = getattr(
            instance,
            "workspace_assigned_members",
            None,
        )
        if assigned_members is None:
            assigned_members = list(
                instance.assigned_members.filter(
                    organization_id=instance.organization_id,
                ).select_related("user")
            )
        else:
            assigned_members = [
                membership
                for membership in assigned_members
                if membership.organization_id == instance.organization_id
            ]
        representation["assigned_members"] = [
            membership.pk for membership in assigned_members
        ]
        representation["assigned_member_details"] = MembershipSerializer(
            assigned_members,
            many=True,
            context=self.context,
        ).data
        return representation

    @transaction.atomic
    def create(self, validated_data):
        parcel_data = validated_data.pop("parcel")
        assigned_members = validated_data.pop("assigned_members", [])
        request = self.context["request"]
        membership = request.user.membership
        validated_data.setdefault("owner", membership)
        requested_code = validated_data.get("code")
        try:
            with transaction.atomic():
                opportunity = Opportunity.objects.create(
                    organization=membership.organization,
                    created_by=request.user,
                    **validated_data,
                )
        except IntegrityError:
            if requested_code and Opportunity.objects.filter(
                organization=membership.organization,
                code=requested_code,
            ).exists():
                raise serializers.ValidationError(
                    {"code": ["Opportunity code is already in use."]}
                ) from None
            raise
        parcel_data.setdefault("name", opportunity.name)
        Parcel.objects.create(opportunity=opportunity, **parcel_data)
        for assigned_membership in assigned_members:
            OpportunityAssignment.objects.create(
                organization=membership.organization,
                opportunity=opportunity,
                membership=assigned_membership,
            )
        return opportunity

    @transaction.atomic
    def update(self, instance, validated_data):
        parcel_data = validated_data.pop("parcel", None)
        assigned_members = validated_data.pop("assigned_members", None)
        for attribute, value in validated_data.items():
            setattr(instance, attribute, value)
        try:
            with transaction.atomic():
                instance.save()
        except IntegrityError:
            if Opportunity.objects.filter(
                organization=instance.organization,
                code=instance.code,
            ).exclude(pk=instance.pk).exists():
                raise serializers.ValidationError(
                    {"code": ["Opportunity code is already in use."]}
                ) from None
            raise
        if parcel_data is not None:
            parcel = instance.parcel
            for attribute, value in parcel_data.items():
                setattr(parcel, attribute, value)
            parcel.save()
        if assigned_members is not None:
            desired_ids = {membership.pk for membership in assigned_members}
            instance.member_assignments.exclude(
                membership_id__in=desired_ids
            ).delete()
            existing_ids = set(
                instance.member_assignments.values_list(
                    "membership_id",
                    flat=True,
                )
            )
            for assigned_membership in assigned_members:
                if assigned_membership.pk in existing_ids:
                    continue
                OpportunityAssignment.objects.create(
                    organization=instance.organization,
                    opportunity=instance,
                    membership=assigned_membership,
                )
                existing_ids.add(assigned_membership.pk)
            if hasattr(instance, "workspace_assigned_members"):
                delattr(instance, "workspace_assigned_members")
            getattr(
                instance,
                "_prefetched_objects_cache",
                {},
            ).pop("assigned_members", None)
        return instance


class OpportunitySearchSerializer(serializers.ModelSerializer):
    parcel = ParcelSerializer(read_only=True)
    owner_details = MembershipSerializer(
        source="owner",
        read_only=True,
        allow_null=True,
    )
    assigned_member_details = MembershipSerializer(
        source="assigned_members",
        many=True,
        read_only=True,
    )
    selected_strategy = serializers.CharField(
        source="selected_financial_scenario.strategy",
        read_only=True,
        allow_null=True,
    )
    approval_state = serializers.SerializerMethodField()
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Opportunity
        fields = [
            "id",
            "code",
            "name",
            "description",
            "status",
            "current_stage",
            "target_date",
            "owner",
            "owner_details",
            "assigned_members",
            "assigned_member_details",
            "selected_financial_scenario",
            "selected_strategy",
            "approval_state",
            "parcel",
            "created_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_approval_state(self, instance):
        return effective_opportunity_search_approval_state(instance)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        owner = instance.owner if instance.owner_id else None
        if owner and owner.organization_id != instance.organization_id:
            representation["owner"] = None
            representation["owner_details"] = None
        selected_scenario = (
            instance.selected_financial_scenario
            if instance.selected_financial_scenario_id
            else None
        )
        if selected_scenario and (
            selected_scenario.organization_id != instance.organization_id
            or selected_scenario.opportunity_id != instance.id
        ):
            representation["selected_financial_scenario"] = None
            representation["selected_strategy"] = None

        assigned_members = getattr(
            instance,
            "workspace_assigned_members",
            None,
        )
        if assigned_members is None:
            assigned_members = list(
                instance.assigned_members.filter(
                    organization_id=instance.organization_id,
                ).select_related("user")
            )
        else:
            assigned_members = [
                membership
                for membership in assigned_members
                if membership.organization_id == instance.organization_id
            ]
        representation["assigned_members"] = [
            membership.pk for membership in assigned_members
        ]
        representation["assigned_member_details"] = MembershipSerializer(
            assigned_members,
            many=True,
            context=self.context,
        ).data
        return representation


def effective_opportunity_search_approval_state(opportunity):
    state = getattr(opportunity, "search_approval_state", "editing")
    if (
        state != Approval.Status.APPROVED
        or opportunity.current_stage not in {2, 5}
    ):
        return state

    stage_records = getattr(
        opportunity,
        "search_effective_stage_records",
        (),
    )
    stage_record = next(
        (
            stage
            for stage in stage_records
            if stage.sequence == opportunity.current_stage
        ),
        None,
    )
    if not stage_record:
        return "editing"
    stage_record.opportunity = opportunity
    approval_history = getattr(stage_record, "approval_history", ())
    if not approval_history:
        return "editing"
    latest_approval = approval_history[0]
    if (
        latest_approval.organization_id != opportunity.organization_id
        or latest_approval.opportunity_id != opportunity.id
        or latest_approval.stage_record_id != stage_record.id
    ):
        return "editing"

    if opportunity.current_stage == 2:
        is_effective = ai_analysis_stage_has_effective_approval(
            stage_record,
            use_loaded_inputs=True,
        )
    else:
        is_effective = finance_stage_has_effective_scenario_approval(
            stage_record
        )
    return Approval.Status.APPROVED if is_effective else "editing"


class FinancialScenarioSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    is_selected = serializers.SerializerMethodField()
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
    )
    updated_by_email = serializers.EmailField(
        source="updated_by.email",
        read_only=True,
    )
    submitted_by_email = serializers.EmailField(
        source="submitted_by.email",
        read_only=True,
        allow_null=True,
    )
    decided_by_email = serializers.EmailField(
        source="decided_by.email",
        read_only=True,
        allow_null=True,
    )
    allowed_actions = serializers.SerializerMethodField()

    PROTECTED_REQUEST_FIELDS = {
        "id",
        "organization",
        "lineage_id",
        "version",
        "revised_from",
        "status",
        "status_label",
        "is_selected",
        "formula_version",
        "calculation_hash",
        *OUTPUT_FIELDS,
        "created_by",
        "created_by_email",
        "updated_by",
        "updated_by_email",
        "submitted_by",
        "submitted_by_email",
        "submitted_at",
        "decided_by",
        "decided_by_email",
        "decided_at",
        "decision_comment",
        "created_at",
        "updated_at",
        "allowed_actions",
    }

    class Meta:
        model = FinancialScenario
        fields = [
            "id",
            "opportunity",
            "name",
            "strategy",
            "lineage_id",
            "version",
            "revised_from",
            "status",
            "status_label",
            "is_selected",
            "formula_version",
            "calculation_hash",
            *INPUT_FIELDS,
            *OUTPUT_FIELDS,
            "created_by_email",
            "updated_by_email",
            "submitted_by_email",
            "submitted_at",
            "decided_by_email",
            "decided_at",
            "decision_comment",
            "created_at",
            "updated_at",
            "allowed_actions",
        ]
        read_only_fields = [
            "id",
            "lineage_id",
            "version",
            "revised_from",
            "status",
            "status_label",
            "is_selected",
            "formula_version",
            "calculation_hash",
            *OUTPUT_FIELDS,
            "created_by_email",
            "updated_by_email",
            "submitted_by_email",
            "submitted_at",
            "decided_by_email",
            "decided_at",
            "decision_comment",
            "created_at",
            "updated_at",
            "allowed_actions",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            try:
                organization = request.user.membership.organization
            except Membership.DoesNotExist:
                self.fields["opportunity"].queryset = Opportunity.objects.none()
            else:
                self.fields["opportunity"].queryset = Opportunity.objects.filter(
                    organization=organization,
                )
        else:
            self.fields["opportunity"].queryset = Opportunity.objects.none()

    def to_internal_value(self, data):
        protected = sorted(self.PROTECTED_REQUEST_FIELDS.intersection(data))
        if protected:
            raise serializers.ValidationError(
                {
                    field: "This field is calculated or managed by the server."
                    for field in protected
                }
            )
        if self.instance is not None and "opportunity" in data:
            raise serializers.ValidationError(
                {"opportunity": "A scenario cannot move to another opportunity."}
            )
        return super().to_internal_value(data)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a scenario name.")
        return value

    def validate(self, attrs):
        instance = self.instance
        strategy = attrs.get(
            "strategy",
            instance.strategy if instance else None,
        )
        if strategy not in {
            FinancialScenario.Strategy.RENT,
            FinancialScenario.Strategy.SELL,
        }:
            raise serializers.ValidationError(
                {"strategy": "Choose rent or sell."}
            )

        effective = {
            field: attrs.get(
                field,
                getattr(instance, field) if instance else None,
            )
            for field in INPUT_FIELDS
        }
        required = list(COMMON_INPUT_FIELDS)
        required.extend(
            RENT_INPUT_FIELDS
            if strategy == FinancialScenario.Strategy.RENT
            else SELL_INPUT_FIELDS
        )
        missing = [field for field in required if effective[field] is None]
        if missing:
            raise serializers.ValidationError(
                {field: "This field is required." for field in missing}
            )

        irrelevant = (
            SELL_INPUT_FIELDS
            if strategy == FinancialScenario.Strategy.RENT
            else RENT_INPUT_FIELDS
        )
        supplied_irrelevant = [
            field
            for field in irrelevant
            if field in attrs and attrs[field] is not None
        ]
        if supplied_irrelevant:
            label = "sell" if strategy == FinancialScenario.Strategy.RENT else "rent"
            raise serializers.ValidationError(
                {
                    field: f"This {label} input does not apply to this strategy."
                    for field in supplied_irrelevant
                }
            )

        nonnegative_fields = [
            "land_cost",
            "hard_cost_per_unit",
            "infrastructure_cost",
            "other_project_costs",
        ]
        if strategy == FinancialScenario.Strategy.RENT:
            nonnegative_fields.extend(
                ["monthly_rent_per_unit", "loan_amount"]
            )
        else:
            nonnegative_fields.append("sale_price_per_unit")
        errors = {}
        for field in nonnegative_fields:
            if not Decimal("0") <= effective[field] <= MAX_MONEY:
                errors[field] = (
                    "Enter an amount from 0 through 10,000,000,000."
                )

        if not 1 <= effective["number_of_units"] <= MAX_UNITS:
            errors["number_of_units"] = (
                "Enter a unit count between 1 and 100,000."
            )
        percentage_fields = ["soft_cost_percentage"]
        if strategy == FinancialScenario.Strategy.RENT:
            percentage_fields.extend(
                [
                    "vacancy_rate",
                    "operating_expense_percentage",
                ]
            )
        else:
            percentage_fields.append("selling_cost_percentage")
        for field in percentage_fields:
            if not Decimal("0") <= effective[field] <= MAX_PERCENTAGE:
                errors[field] = "Enter a percentage from 0 through 100."
        if strategy == FinancialScenario.Strategy.RENT:
            if not Decimal("0") <= effective["interest_rate"] <= MAX_INTEREST_RATE:
                errors["interest_rate"] = (
                    "Enter an interest rate from 0 through 50."
                )
            if not Decimal("0") < effective["cap_rate"] <= MAX_CAP_RATE:
                errors["cap_rate"] = (
                    "Enter a cap rate greater than 0 and no more than 50."
                )
            if not (
                1
                <= effective["amortization_months"]
                <= MAX_AMORTIZATION_MONTHS
            ):
                errors["amortization_months"] = (
                    "Enter an amortization term from 1 through 600 months."
                )
        if errors:
            raise serializers.ValidationError(errors)

        if instance:
            if instance.status == FinancialScenario.Status.APPROVED:
                raise serializers.ValidationError(
                    {
                        "scenario": (
                            "Approved scenarios are immutable. Create a revision."
                        )
                    }
                )
            if instance.status == FinancialScenario.Status.SUBMITTED:
                raise serializers.ValidationError(
                    {
                        "scenario": (
                            "Submitted scenarios cannot be edited while awaiting "
                            "a decision."
                        )
                    }
                )
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        opportunity = validated_data.pop("opportunity")
        inputs = scenario_input_values(
            validated_data,
            validated_data["strategy"],
        )
        calculated = calculate_financial_scenario(
            validated_data["strategy"],
            inputs,
        )
        return FinancialScenario.objects.create(
            organization=opportunity.organization,
            opportunity=opportunity,
            created_by=request.user,
            updated_by=request.user,
            **validated_data,
            **{
                field: value
                for field, value in inputs.items()
                if field not in validated_data
            },
            **calculated,
        )

    def update(self, instance, validated_data):
        return apply_scenario_calculation(
            instance,
            validated_data,
            actor=self.context["request"].user,
        )

    def get_is_selected(self, instance):
        return (
            instance.opportunity.selected_financial_scenario_id
            == instance.id
        )

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        return allowed_financial_scenario_actions(instance, membership)


class FinancialScenarioNameSerializer(serializers.Serializer):
    name = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=False,
        trim_whitespace=True,
    )


class AIAnalysisCreateSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {"opportunity", "idempotency_key"}

    opportunity = serializers.UUIDField()
    idempotency_key = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is managed by the AI analysis service."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)

    def validate_idempotency_key(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError(
                "Provide a non-empty idempotency key."
            )
        return value


class AIAnalysisRetrySerializer(serializers.Serializer):
    ALLOWED_FIELDS = {"idempotency_key"}

    idempotency_key = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is managed by the AI analysis service."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)

    def validate_idempotency_key(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError(
                "Provide a non-empty idempotency key."
            )
        return value


class AIAnalysisJobSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = Job
        fields = [
            "id",
            "status",
            "status_label",
            "attempts",
            "progress",
            "safe_error_code",
            "safe_error_message",
            "created_at",
            "updated_at",
            "started_at",
            "completed_at",
            "failed_at",
            "cancelled_at",
            "expires_at",
        ]
        read_only_fields = fields


class AIAnalysisSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    review_status_label = serializers.CharField(
        source="get_review_status_display",
        read_only=True,
    )
    is_selected = serializers.SerializerMethodField()
    input_is_current = serializers.SerializerMethodField()
    model = serializers.CharField(source="model_name", read_only=True)
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
    )
    reviewed_by_email = serializers.EmailField(
        source="reviewed_by.email",
        read_only=True,
        allow_null=True,
    )
    job = AIAnalysisJobSerializer(read_only=True)
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = AIAnalysis
        fields = [
            "id",
            "opportunity",
            "version",
            "source_analysis",
            "status",
            "status_label",
            "review_status",
            "review_status_label",
            "is_selected",
            "input_is_current",
            "input_snapshot",
            "provider",
            "model",
            "prompt_version",
            "schema_version",
            "result",
            "usage",
            "estimated_cost_usd",
            "safe_error_code",
            "safe_error_message",
            "created_by_email",
            "reviewed_by_email",
            "job",
            "created_at",
            "updated_at",
            "started_at",
            "validating_at",
            "completed_at",
            "failed_at",
            "cancelled_at",
            "reviewed_at",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_is_selected(self, instance):
        return instance.opportunity.selected_ai_analysis_id == instance.id

    def get_input_is_current(self, instance):
        from .ai_services import ai_analysis_matches_current_inputs

        return ai_analysis_matches_current_inputs(instance)

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if (
            membership.organization_id != instance.organization_id
            or membership.role == Membership.Role.VIEWER
            or instance.opportunity.status != Opportunity.Status.ACTIVE
            or instance.opportunity.current_stage != 2
        ):
            return []
        if instance.status in {
            AIAnalysis.Status.QUEUED,
            AIAnalysis.Status.RUNNING,
            AIAnalysis.Status.VALIDATING,
        }:
            return ["cancel"]
        if instance.status in {
            AIAnalysis.Status.COMPLETED,
            AIAnalysis.Status.FAILED,
            AIAnalysis.Status.CANCELLED,
        }:
            return ["retry"]
        return []


class DocumentUploadSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {"opportunity", "stage_record", "file"}

    opportunity = serializers.UUIDField()
    stage_record = serializers.UUIDField(required=False, allow_null=True)
    file = serializers.FileField(allow_empty_file=False, write_only=True)

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is not accepted for document uploads."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)


class DocumentReplaceSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {"file"}

    file = serializers.FileField(allow_empty_file=False, write_only=True)

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "Replacement uploads accept only a file."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)


class DocumentSerializer(serializers.ModelSerializer):
    scan_status_label = serializers.CharField(
        source="get_scan_status_display",
        read_only=True,
    )
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
    )
    archived_by_email = serializers.EmailField(
        source="archived_by.email",
        read_only=True,
        allow_null=True,
    )
    scan_job = AIAnalysisJobSerializer(read_only=True)
    is_archived = serializers.SerializerMethodField()
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "opportunity",
            "stage_record",
            "document_group_id",
            "version",
            "replaces",
            "is_current",
            "original_filename",
            "extension",
            "reported_content_type",
            "detected_content_type",
            "size_bytes",
            "sha256",
            "scan_status",
            "scan_status_label",
            "scan_job",
            "scanner_provider",
            "scanner_version",
            "safe_error_code",
            "safe_error_message",
            "created_by_email",
            "created_at",
            "updated_at",
            "scan_started_at",
            "scan_completed_at",
            "released_at",
            "failed_at",
            "archived_at",
            "archived_by_email",
            "is_archived",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_is_archived(self, instance):
        return instance.archived_at is not None

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if membership.organization_id != instance.organization_id:
            return []

        actions = []
        if instance.scan_status == "clean":
            actions.append("download")
        if (
            instance.archived_at is None
            and instance.is_current
            and membership.role != Membership.Role.VIEWER
        ):
            actions.extend(["replace", "archive"])
        return actions


class AwareDateTimeField(serializers.DateTimeField):
    _OFFSET_PATTERN = re.compile(r"(?:Z|[+-]\d{2}:\d{2})$", re.IGNORECASE)

    def to_internal_value(self, value):
        if (
            isinstance(value, str)
            and value.strip()
            and not self._OFFSET_PATTERN.search(value.strip())
        ):
            raise serializers.ValidationError(
                "Include an explicit UTC offset, such as Z or -05:00.",
                code="timezone_required",
            )
        parsed = super().to_internal_value(value)
        if parsed is not None:
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise serializers.ValidationError(
                    "Include an explicit UTC offset.",
                    code="timezone_required",
                )
            return parsed.astimezone(datetime_timezone.utc)
        return parsed


class TaskWriteSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {
        "opportunity",
        "stage_record",
        "title",
        "description",
        "status",
        "priority",
        "assignee",
        "due_at",
    }

    opportunity = serializers.UUIDField(required=False)
    stage_record = serializers.UUIDField(required=False, allow_null=True)
    title = serializers.CharField(max_length=200, required=False)
    description = serializers.CharField(
        max_length=5000,
        required=False,
        allow_blank=True,
        trim_whitespace=False,
    )
    status = serializers.ChoiceField(choices=Task.Status.choices, required=False)
    priority = serializers.ChoiceField(choices=Task.Priority.choices, required=False)
    assignee = serializers.UUIDField(required=False, allow_null=True)
    due_at = AwareDateTimeField(required=False, allow_null=True)

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is not accepted for tasks."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)


class TaskSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    priority_label = serializers.CharField(
        source="get_priority_display",
        read_only=True,
    )
    created_by = serializers.UUIDField(source="created_by_id", read_only=True)
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
    )
    created_by_name = serializers.SerializerMethodField()
    assignee = serializers.UUIDField(
        source="assignee_id",
        read_only=True,
        allow_null=True,
    )
    assignee_user_id = serializers.SerializerMethodField()
    assignee_email = serializers.SerializerMethodField()
    assignee_name = serializers.SerializerMethodField()
    workspace_timezone = serializers.CharField(
        source="organization.timezone_name",
        read_only=True,
    )
    due_at_local = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id",
            "opportunity",
            "stage_record",
            "title",
            "description",
            "status",
            "status_label",
            "priority",
            "priority_label",
            "created_by",
            "created_by_email",
            "created_by_name",
            "assignee",
            "assignee_user_id",
            "assignee_email",
            "assignee_name",
            "due_at",
            "due_at_local",
            "workspace_timezone",
            "completed_at",
            "is_overdue",
            "created_at",
            "updated_at",
            "allowed_actions",
        ]
        read_only_fields = fields

    @staticmethod
    def _display_name(user):
        if not user:
            return None
        name = f"{user.first_name} {user.last_name}".strip()
        return name or user.email

    def get_created_by_name(self, instance):
        return self._display_name(instance.created_by)

    def get_assignee_user_id(self, instance):
        if not instance.assignee_id:
            return None
        return str(instance.assignee.user_id)

    def get_assignee_email(self, instance):
        if not instance.assignee_id:
            return None
        return instance.assignee.user.email

    def get_assignee_name(self, instance):
        if not instance.assignee_id:
            return None
        return self._display_name(instance.assignee.user)

    def get_due_at_local(self, instance):
        if not instance.due_at:
            return None
        return instance.due_at.astimezone(
            ZoneInfo(instance.organization.timezone_name)
        ).isoformat()

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if (
            membership.organization_id != instance.organization_id
            or membership.role == Membership.Role.VIEWER
        ):
            return []
        return ["edit"]


class CommentCreateSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {"opportunity", "task", "body"}

    opportunity = serializers.UUIDField(required=False)
    task = serializers.UUIDField(required=False)
    body = serializers.CharField(
        max_length=10000,
        trim_whitespace=False,
    )

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is not accepted for comments."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)

    def validate(self, attrs):
        if ("opportunity" in attrs) == ("task" in attrs):
            raise serializers.ValidationError(
                "Provide exactly one opportunity or task."
            )
        return attrs


class CommentEditSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {"body"}

    body = serializers.CharField(
        max_length=10000,
        trim_whitespace=False,
    )

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "Only the comment body can be edited."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)


class CommentSerializer(serializers.ModelSerializer):
    author = serializers.UUIDField(source="author_id", read_only=True)
    author_email = serializers.EmailField(source="author.email", read_only=True)
    author_name = serializers.SerializerMethodField()
    is_edited = serializers.BooleanField(read_only=True)
    target_opportunity = serializers.SerializerMethodField()
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id",
            "opportunity",
            "task",
            "target_opportunity",
            "body",
            "author",
            "author_email",
            "author_name",
            "created_at",
            "updated_at",
            "edited_at",
            "is_edited",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_author_name(self, instance):
        name = f"{instance.author.first_name} {instance.author.last_name}".strip()
        return name or instance.author.email

    def get_target_opportunity(self, instance):
        return str(instance.target_opportunity.pk)

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if (
            membership.organization_id != instance.organization_id
            or membership.role == Membership.Role.VIEWER
            or instance.author_id != request.user.pk
        ):
            return []
        return ["edit"]


class NotificationSerializer(serializers.ModelSerializer):
    notification_type_label = serializers.CharField(
        source="get_notification_type_display",
        read_only=True,
    )
    is_read = serializers.BooleanField(read_only=True)
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            "id",
            "notification_type",
            "notification_type_label",
            "title",
            "message",
            "related_resource_type",
            "related_resource_id",
            "read_at",
            "is_read",
            "created_at",
            "updated_at",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if (
            not request
            or not request.user.is_authenticated
            or request.user.pk != instance.recipient_id
            or instance.is_read
        ):
            return []
        return ["mark_read"]


class JobCreateSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {
        "job_type",
        "idempotency_key",
        "related_resource_type",
        "related_resource_id",
    }

    job_type = serializers.ChoiceField(choices=Job.Type.choices)
    idempotency_key = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )
    related_resource_type = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
    )
    related_resource_id = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
    )

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is not accepted for placeholder jobs."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)

    def validate_idempotency_key(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError(
                "Provide a non-empty idempotency key."
            )
        return value

    def validate_job_type(self, value):
        if value == Job.Type.AI_ANALYSIS:
            raise serializers.ValidationError(
                "Use the AI analysis endpoint to create this job type."
            )
        if value == Job.Type.MALWARE_SCANNING:
            raise serializers.ValidationError(
                "Use the document upload endpoint to create malware scan jobs."
            )
        if value in {
            Job.Type.PDF_GENERATION,
            Job.Type.CSV_EXPORT,
        }:
            raise serializers.ValidationError(
                "Use the reports and exports endpoint to create this job type."
            )
        return value

    def validate(self, attrs):
        resource_type = attrs.get("related_resource_type", "")
        resource_id = attrs.get("related_resource_id", "")
        if bool(resource_type) != bool(resource_id):
            raise serializers.ValidationError(
                {
                    "related_resource": (
                        "Provide both related resource type and ID, or omit both."
                    )
                }
            )
        if (
            attrs["job_type"] == Job.Type.TRANSACTIONAL_EMAIL
            and resource_type == "notification"
        ):
            raise serializers.ValidationError(
                {
                    "related_resource_type": (
                        "Notification email jobs are created only by the "
                        "notification service."
                    )
                }
            )
        return attrs


class JobSerializer(serializers.ModelSerializer):
    job_type_label = serializers.CharField(
        source="get_job_type_display",
        read_only=True,
    )
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
    )
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = Job
        fields = [
            "id",
            "job_type",
            "job_type_label",
            "status",
            "status_label",
            "created_by_email",
            "created_at",
            "updated_at",
            "started_at",
            "completed_at",
            "failed_at",
            "cancelled_at",
            "expires_at",
            "attempts",
            "progress",
            "safe_error_code",
            "safe_error_message",
            "idempotency_key",
            "related_resource_type",
            "related_resource_id",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if (
            membership.organization_id != instance.organization_id
            or membership.role == Membership.Role.VIEWER
        ):
            return []
        if instance.status in {
            Job.Status.QUEUED,
            Job.Status.RUNNING,
        }:
            return ["cancel"]
        return []


class ExportCreateSerializer(serializers.Serializer):
    ALLOWED_FIELDS = {
        "export_type",
        "opportunity",
        "filters",
        "idempotency_key",
    }

    export_type = serializers.ChoiceField(choices=ExportRecord.Type.choices)
    opportunity = serializers.UUIDField(
        required=False,
        allow_null=True,
        default=None,
    )
    filters = serializers.JSONField(
        required=False,
        default=dict,
    )
    idempotency_key = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )

    def to_internal_value(self, data):
        unexpected = sorted(set(data) - self.ALLOWED_FIELDS)
        if unexpected:
            raise serializers.ValidationError(
                {
                    field: "This field is not accepted."
                    for field in unexpected
                }
            )
        return super().to_internal_value(data)

    def validate(self, attrs):
        export_type = attrs["export_type"]
        opportunity = attrs.get("opportunity")
        filters = attrs.get("filters", {})
        if export_type == ExportRecord.Type.OPPORTUNITY_CSV:
            if opportunity:
                raise serializers.ValidationError(
                    {
                        "opportunity": (
                            "Opportunity CSV exports cover the active "
                            "workspace search."
                        )
                    }
                )
        elif not opportunity:
            raise serializers.ValidationError(
                {"opportunity": "Choose an opportunity for this report."}
            )
        if (
            export_type != ExportRecord.Type.OPPORTUNITY_CSV
            and filters not in ({}, None)
        ):
            raise serializers.ValidationError(
                {"filters": "PDF reports do not accept search filters."}
            )
        return attrs


class ExportRetrySerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
    )


class ExportRecordSerializer(serializers.ModelSerializer):
    export_type_label = serializers.CharField(
        source="get_export_type_display",
        read_only=True,
    )
    file_format_label = serializers.CharField(
        source="get_file_format_display",
        read_only=True,
    )
    status_label = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    requested_by_email = serializers.EmailField(
        source="requested_by.email",
        read_only=True,
    )
    approved_by_email = serializers.EmailField(
        source="approved_by.email",
        read_only=True,
        allow_null=True,
    )
    opportunity_name = serializers.CharField(
        source="opportunity.name",
        read_only=True,
        allow_null=True,
    )
    opportunity_code = serializers.CharField(
        source="opportunity.code",
        read_only=True,
        allow_null=True,
    )
    is_approved = serializers.BooleanField(read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    job = JobSerializer(read_only=True)
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = ExportRecord
        fields = [
            "id",
            "export_type",
            "export_type_label",
            "file_format",
            "file_format_label",
            "status",
            "status_label",
            "opportunity",
            "opportunity_name",
            "opportunity_code",
            "requested_by_email",
            "approved_by_email",
            "approved_at",
            "is_approved",
            "is_expired",
            "retry_of",
            "filename",
            "content_type",
            "size_bytes",
            "safe_error_code",
            "safe_error_message",
            "created_at",
            "updated_at",
            "started_at",
            "completed_at",
            "failed_at",
            "cancelled_at",
            "expires_at",
            "expired_at",
            "last_downloaded_at",
            "job",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_allowed_actions(self, instance):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return []
        try:
            membership = request.user.membership
        except Membership.DoesNotExist:
            return []
        if membership.organization_id != instance.organization_id:
            return []
        now = timezone.now()
        completed_and_current = bool(
            instance.status == ExportRecord.Status.COMPLETED
            and instance.expires_at
            and instance.expires_at > now
        )
        if membership.role == Membership.Role.VIEWER:
            return (
                ["download"]
                if completed_and_current and instance.is_approved
                else []
            )
        actions = []
        if instance.status in {
            ExportRecord.Status.QUEUED,
            ExportRecord.Status.RUNNING,
        }:
            actions.append("cancel")
        if instance.status in {
            ExportRecord.Status.FAILED,
            ExportRecord.Status.CANCELLED,
            ExportRecord.Status.EXPIRED,
        } or instance.is_expired:
            actions.append("retry")
        if completed_and_current:
            actions.append("download")
            if (
                membership.role == Membership.Role.OWNER
                and not instance.is_approved
            ):
                actions.append("approve")
        return actions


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
