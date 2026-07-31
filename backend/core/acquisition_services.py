import hashlib
import json
from decimal import Decimal

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from .exceptions import ApprovalConflict
from .models import (
    Acquisition,
    AcquisitionChecklistItem,
    AcquisitionContact,
    AcquisitionGateApproval,
    Membership,
    Notification,
    StageRecord,
)
from .services import record_audit


ACQUISITION_STAGE_SEQUENCE = 3
ACQUISITION_STAGE_KEY = "acquire_land"

STATUS_TRANSITIONS = {
    Acquisition.Status.EVALUATING: {
        Acquisition.Status.LOI_DRAFTED,
    },
    Acquisition.Status.LOI_DRAFTED: {
        Acquisition.Status.EVALUATING,
        Acquisition.Status.OFFER_SUBMITTED,
        Acquisition.Status.NEGOTIATING,
    },
    Acquisition.Status.OFFER_SUBMITTED: {
        Acquisition.Status.NEGOTIATING,
        Acquisition.Status.UNDER_CONTRACT,
    },
    Acquisition.Status.NEGOTIATING: {
        Acquisition.Status.OFFER_SUBMITTED,
        Acquisition.Status.UNDER_CONTRACT,
    },
    Acquisition.Status.UNDER_CONTRACT: {
        Acquisition.Status.DUE_DILIGENCE,
        Acquisition.Status.CLOSING_SCHEDULED,
    },
    Acquisition.Status.DUE_DILIGENCE: {
        Acquisition.Status.UNDER_CONTRACT,
        Acquisition.Status.CLOSING_SCHEDULED,
    },
    Acquisition.Status.CLOSING_SCHEDULED: {
        Acquisition.Status.DUE_DILIGENCE,
        Acquisition.Status.ACQUIRED,
    },
    Acquisition.Status.ACQUIRED: set(),
    Acquisition.Status.TERMINATED: set(),
}

GATE_FIELDS = {
    AcquisitionGateApproval.Gate.OFFER: (
        "initial_offer_amount",
        "loi_date",
        "financing_contingency",
        "inspection_contingency",
        "entitlement_contingency",
        "special_terms",
    ),
    AcquisitionGateApproval.Gate.PURCHASE_AGREEMENT: (
        "accepted_purchase_price",
        "earnest_money_deposit",
        "option_extension_fees",
        "contract_execution_date",
        "earnest_money_due_date",
        "due_diligence_deadline",
        "financing_deadline",
        "entitlement_deadline",
        "scheduled_closing_date",
        "financing_contingency",
        "inspection_contingency",
        "entitlement_contingency",
        "special_terms",
    ),
    AcquisitionGateApproval.Gate.CLOSING: (
        "accepted_purchase_price",
        "contract_execution_date",
        "due_diligence_deadline",
        "financing_deadline",
        "entitlement_deadline",
        "scheduled_closing_date",
    ),
    AcquisitionGateApproval.Gate.TERMINATION: (
        "notes",
        "special_terms",
    ),
}


def _json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def ensure_acquisition_reader(*, acquisition, actor):
    try:
        membership = actor.membership
    except Membership.DoesNotExist:
        raise PermissionDenied("Workspace access is required.") from None
    if (
        not actor.is_active
        or membership.organization_id != acquisition.organization_id
    ):
        raise PermissionDenied("This acquisition is not available.")
    return membership


def ensure_acquisition_mutator(*, acquisition, actor):
    membership = ensure_acquisition_reader(
        acquisition=acquisition,
        actor=actor,
    )
    if membership.role == Membership.Role.VIEWER:
        raise PermissionDenied("Viewer accounts have read-only access.")
    if (
        acquisition.opportunity.status != acquisition.opportunity.Status.ACTIVE
        or acquisition.opportunity.current_stage != ACQUISITION_STAGE_SEQUENCE
        or acquisition.stage_record.status != StageRecord.Status.CURRENT
    ):
        raise serializers.ValidationError(
            {
                "acquisition": (
                    "Acquisition details can only be changed while Site "
                    "Control & Acquisition is the current active stage."
                )
            }
        )
    if acquisition.status in {
        Acquisition.Status.ACQUIRED,
        Acquisition.Status.TERMINATED,
    }:
        raise serializers.ValidationError(
            {"acquisition": "Completed acquisitions are read-only."}
        )
    return membership


def ensure_acquisition_owner(*, acquisition, actor):
    membership = ensure_acquisition_mutator(
        acquisition=acquisition,
        actor=actor,
    )
    if membership.role != Membership.Role.OWNER:
        raise PermissionDenied(
            "Only an organization owner can decide acquisition gates."
        )
    return membership


@transaction.atomic
def create_acquisition(*, opportunity, actor):
    try:
        membership = actor.membership
    except Membership.DoesNotExist:
        raise PermissionDenied("Workspace access is required.") from None
    if (
        membership.organization_id != opportunity.organization_id
        or membership.role == Membership.Role.VIEWER
    ):
        raise PermissionDenied("This opportunity is not available.")
    if (
        opportunity.status != opportunity.Status.ACTIVE
        or opportunity.current_stage != ACQUISITION_STAGE_SEQUENCE
    ):
        raise serializers.ValidationError(
            {
                "opportunity": (
                    "Site Control & Acquisition must be the current stage "
                    "before its workspace can be created."
                )
            }
        )
    stage_record = StageRecord.objects.select_for_update().get(
        opportunity=opportunity,
        sequence=ACQUISITION_STAGE_SEQUENCE,
        key=ACQUISITION_STAGE_KEY,
        status=StageRecord.Status.CURRENT,
    )
    acquisition, created = Acquisition.objects.get_or_create(
        opportunity=opportunity,
        defaults={
            "organization": opportunity.organization,
            "stage_record": stage_record,
            "created_by": actor,
            "updated_by": actor,
        },
    )
    if created:
        AcquisitionChecklistItem.objects.bulk_create(
            [
                AcquisitionChecklistItem(
                    organization=opportunity.organization,
                    opportunity=opportunity,
                    acquisition=acquisition,
                    item_type=item_type,
                )
                for item_type in AcquisitionChecklistItem.ItemType.values
            ]
        )
        record_audit(
            organization=opportunity.organization,
            actor=actor,
            event_type="acquisition.created",
            target=acquisition,
            description="Site Control & Acquisition workspace created.",
        )
    return acquisition, created


def acquisition_gate_snapshot(acquisition, gate):
    fields = GATE_FIELDS[gate]
    snapshot = {
        "schema_version": 1,
        "organization_id": str(acquisition.organization_id),
        "opportunity_id": str(acquisition.opportunity_id),
        "acquisition_id": str(acquisition.pk),
        "gate": gate,
        "terms": {
            field: _json_value(getattr(acquisition, field))
            for field in fields
        },
    }
    if gate == AcquisitionGateApproval.Gate.CLOSING:
        snapshot["checklist"] = [
            {
                "item_type": item.item_type,
                "status": item.status,
            }
            for item in acquisition.checklist_items.order_by("item_type")
        ]
        snapshot["contacts"] = [
            {
                "role": contact.role,
                "name": contact.name,
                "company": contact.company,
                "email": contact.email,
                "phone": contact.phone,
            }
            for contact in acquisition.contacts.order_by("role")
        ]
    return snapshot


def acquisition_gate_digest(acquisition, gate):
    canonical = json.dumps(
        acquisition_gate_snapshot(acquisition, gate),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def latest_acquisition_gate(acquisition, gate, *, for_update=False):
    queryset = acquisition.gate_approvals.filter(gate=gate).select_related(
        "requested_by",
        "decided_by",
        "staled_by",
    )
    if for_update:
        queryset = queryset.select_for_update(of=("self",))
    return queryset.order_by("-attempt", "-requested_at").first()


def acquisition_gate_is_effective(acquisition, gate):
    approval = latest_acquisition_gate(acquisition, gate)
    return bool(
        approval
        and approval.status == AcquisitionGateApproval.Status.APPROVED
        and not approval.stale_at
        and approval.material_digest == acquisition_gate_digest(acquisition, gate)
    )


def _mark_gate_stale(approval, *, actor, reason):
    if approval.stale_at or approval.status not in {
        AcquisitionGateApproval.Status.REQUESTED,
        AcquisitionGateApproval.Status.APPROVED,
    }:
        return approval
    approval.stale_at = timezone.now()
    approval.staled_by = actor
    approval.stale_reason = reason[:500]
    approval.save(
        update_fields=["stale_at", "staled_by", "stale_reason"]
    )
    record_audit(
        organization=approval.organization,
        actor=actor,
        event_type="acquisition.gate_stale",
        target=approval,
        description=f"{approval.get_gate_display()} became stale.",
        metadata={
            "acquisition_id": str(approval.acquisition_id),
            "gate": approval.gate,
            "attempt": approval.attempt,
        },
    )
    return approval


def stale_changed_acquisition_gates(acquisition, *, actor):
    for gate in AcquisitionGateApproval.Gate.values:
        approval = latest_acquisition_gate(
            acquisition,
            gate,
            for_update=True,
        )
        if (
            approval
            and not approval.stale_at
            and approval.status
            in {
                AcquisitionGateApproval.Status.REQUESTED,
                AcquisitionGateApproval.Status.APPROVED,
            }
            and approval.material_digest
            != acquisition_gate_digest(acquisition, gate)
        ):
            _mark_gate_stale(
                approval,
                actor=actor,
                reason="Material acquisition details changed.",
            )


def validate_status_transition(acquisition, new_status, *, current_status=None):
    source_status = current_status or acquisition.status
    if new_status == source_status:
        return
    if new_status == Acquisition.Status.TERMINATED:
        raise serializers.ValidationError(
            {
                "status": (
                    "Use the Terminate acquisition gate to end this transaction."
                )
            }
        )
    if new_status not in STATUS_TRANSITIONS[source_status]:
        raise serializers.ValidationError(
            {
                "status": (
                    f"Cannot move from {Acquisition.Status(source_status).label} to "
                    f"{Acquisition.Status(new_status).label}."
                )
            }
        )
    if (
        new_status == Acquisition.Status.OFFER_SUBMITTED
        and not acquisition_gate_is_effective(
            acquisition,
            AcquisitionGateApproval.Gate.OFFER,
        )
    ):
        raise ApprovalConflict(
            "offer_approval_required",
            "Approve the offer before marking it submitted.",
        )
    if (
        new_status
        in {
            Acquisition.Status.UNDER_CONTRACT,
            Acquisition.Status.DUE_DILIGENCE,
            Acquisition.Status.CLOSING_SCHEDULED,
        }
        and not acquisition_gate_is_effective(
            acquisition,
            AcquisitionGateApproval.Gate.PURCHASE_AGREEMENT,
        )
    ):
        raise ApprovalConflict(
            "purchase_agreement_approval_required",
            "Approve the executed purchase agreement before continuing.",
        )
    if new_status == Acquisition.Status.ACQUIRED:
        if not acquisition.actual_closing_date:
            raise serializers.ValidationError(
                {
                    "actual_closing_date": (
                        "Record the actual closing date before marking acquired."
                    )
                }
            )
        if not acquisition_gate_is_effective(
            acquisition,
            AcquisitionGateApproval.Gate.CLOSING,
        ):
            raise ApprovalConflict(
                "closing_approval_required",
                "Approve closing before marking the property acquired.",
            )


def _validate_gate_request(acquisition, gate, comment):
    if gate == AcquisitionGateApproval.Gate.OFFER:
        if not acquisition.initial_offer_amount:
            raise serializers.ValidationError(
                {"initial_offer_amount": "Enter an offer amount first."}
            )
        if acquisition.status not in {
            Acquisition.Status.EVALUATING,
            Acquisition.Status.LOI_DRAFTED,
            Acquisition.Status.NEGOTIATING,
        }:
            raise serializers.ValidationError(
                {"gate": "The offer gate is not available at this status."}
            )
    elif gate == AcquisitionGateApproval.Gate.PURCHASE_AGREEMENT:
        missing = {}
        if not acquisition.accepted_purchase_price:
            missing["accepted_purchase_price"] = (
                "Enter the accepted purchase price first."
            )
        if not acquisition.contract_execution_date:
            missing["contract_execution_date"] = (
                "Enter the contract execution date first."
            )
        if missing:
            raise serializers.ValidationError(missing)
        if acquisition.status not in {
            Acquisition.Status.OFFER_SUBMITTED,
            Acquisition.Status.NEGOTIATING,
        }:
            raise serializers.ValidationError(
                {
                    "gate": (
                        "The purchase agreement gate is available after an offer "
                        "is submitted or while negotiating."
                    )
                }
            )
    elif gate == AcquisitionGateApproval.Gate.CLOSING:
        if acquisition.status not in {
            Acquisition.Status.UNDER_CONTRACT,
            Acquisition.Status.DUE_DILIGENCE,
            Acquisition.Status.CLOSING_SCHEDULED,
        }:
            raise serializers.ValidationError(
                {"gate": "The closing gate is not available at this status."}
            )
        if not acquisition.scheduled_closing_date:
            raise serializers.ValidationError(
                {
                    "scheduled_closing_date": (
                        "Enter the scheduled closing date first."
                    )
                }
            )
        if not acquisition_gate_is_effective(
            acquisition,
            AcquisitionGateApproval.Gate.PURCHASE_AGREEMENT,
        ):
            raise ApprovalConflict(
                "purchase_agreement_approval_required",
                "Approve the executed purchase agreement before requesting closing.",
            )
        incomplete = acquisition.checklist_items.exclude(
            status__in={
                AcquisitionChecklistItem.Status.COMPLETE,
                AcquisitionChecklistItem.Status.WAIVED,
            }
        )
        if incomplete.exists():
            raise serializers.ValidationError(
                {
                    "checklist": (
                        "Complete or explicitly waive every due-diligence item "
                        "before requesting closing approval."
                    )
                }
            )
    elif gate == AcquisitionGateApproval.Gate.TERMINATION:
        if not comment.strip():
            raise serializers.ValidationError(
                {"comment": "A termination reason is required."}
            )


def _notify_gate_request(approval):
    from .collaboration_services import create_notification

    owners = Membership.objects.select_related("user").filter(
        organization=approval.organization,
        role=Membership.Role.OWNER,
        user__is_active=True,
    )
    for owner in owners:
        create_notification(
            organization=approval.organization,
            recipient=owner.user,
            notification_type=Notification.Type.APPROVAL_REQUEST,
            title="Acquisition decision requested",
            message=f"{approval.get_gate_display()} is ready for review.",
            dedupe_key=f"acquisition-gate-request:{approval.pk}:{owner.pk}",
            related_resource_type="acquisition_gate_approval",
            related_resource_id=str(approval.pk),
            actor=approval.requested_by,
        )


def _notify_gate_result(approval):
    from .collaboration_services import create_notification

    create_notification(
        organization=approval.organization,
        recipient=approval.requested_by,
        notification_type=Notification.Type.APPROVAL_RESULT,
        title="Acquisition decision recorded",
        message=(
            f"{approval.get_gate_display()} was "
            f"{approval.get_status_display().lower()}."
        ),
        dedupe_key=f"acquisition-gate-result:{approval.pk}",
        related_resource_type="acquisition_gate_approval",
        related_resource_id=str(approval.pk),
        actor=approval.decided_by,
    )


@transaction.atomic
def submit_acquisition_gate(
    *,
    acquisition,
    gate,
    actor,
    comment="",
    direct_owner_decision=False,
    record_request_event=True,
    notify_owner=True,
):
    membership = ensure_acquisition_mutator(
        acquisition=acquisition,
        actor=actor,
    )
    if (
        membership.role == Membership.Role.OWNER
        and not direct_owner_decision
    ):
        raise ApprovalConflict(
            "owner_direct_decision_required",
            "Organization Owners make acquisition decisions directly.",
        )
    if (
        direct_owner_decision
        and membership.role != Membership.Role.OWNER
    ):
        raise PermissionDenied(
            "Only an organization owner can make a direct decision."
        )
    if gate not in AcquisitionGateApproval.Gate.values:
        raise serializers.ValidationError({"gate": "Select a valid gate."})
    _validate_gate_request(acquisition, gate, comment)
    previous = latest_acquisition_gate(acquisition, gate, for_update=True)
    if previous and previous.effective_state == "requested":
        raise ApprovalConflict(
            "acquisition_gate_requested",
            "This acquisition decision is already awaiting review.",
        )
    if (
        previous
        and previous.effective_state == "approved"
        and previous.material_digest == acquisition_gate_digest(acquisition, gate)
    ):
        raise ApprovalConflict(
            "acquisition_gate_approved",
            "This acquisition decision is already approved.",
        )
    attempt = (
        acquisition.gate_approvals.filter(gate=gate).aggregate(
            maximum=Max("attempt")
        )["maximum"]
        or 0
    ) + 1
    snapshot = acquisition_gate_snapshot(acquisition, gate)
    approval = AcquisitionGateApproval.objects.create(
        organization=acquisition.organization,
        opportunity=acquisition.opportunity,
        acquisition=acquisition,
        stage_record=acquisition.stage_record,
        gate=gate,
        attempt=attempt,
        material_snapshot=snapshot,
        material_digest=acquisition_gate_digest(acquisition, gate),
        requested_by=actor,
        request_comment=comment.strip(),
        direct_owner_decision=direct_owner_decision,
    )
    if record_request_event:
        record_audit(
            organization=acquisition.organization,
            actor=actor,
            event_type="acquisition.gate_requested",
            target=approval,
            description=f"{approval.get_gate_display()} requested.",
            metadata={
                "acquisition_id": str(acquisition.pk),
                "gate": gate,
                "attempt": attempt,
            },
        )
    if notify_owner:
        transaction.on_commit(lambda: _notify_gate_request(approval))
    return approval


@transaction.atomic
def decide_acquisition_gate(
    *,
    acquisition,
    gate,
    actor,
    approved,
    comment="",
    confirm_self_approval=False,
):
    ensure_acquisition_owner(acquisition=acquisition, actor=actor)
    approval = latest_acquisition_gate(acquisition, gate, for_update=True)
    direct_owner_decision = bool(
        approved
        and (
            not approval
            or approval.status != approval.Status.REQUESTED
        )
    )
    if direct_owner_decision:
        if not confirm_self_approval:
            raise serializers.ValidationError(
                {
                    "confirm_self_approval": (
                        "Confirm that you reviewed the displayed acquisition "
                        "snapshot and authorize this material decision."
                    )
                }
            )
        approval = submit_acquisition_gate(
            acquisition=acquisition,
            gate=gate,
            actor=actor,
            comment=comment,
            direct_owner_decision=True,
            record_request_event=False,
            notify_owner=False,
        )
    elif not approval or approval.status != approval.Status.REQUESTED:
        raise ApprovalConflict(
            "acquisition_gate_not_requested",
            "There is no pending acquisition decision for this gate.",
        )
    if approval.stale_at or (
        approval.material_digest != acquisition_gate_digest(acquisition, gate)
    ):
        _mark_gate_stale(
            approval,
            actor=actor,
            reason="Material acquisition details changed.",
        )
        raise ApprovalConflict(
            "acquisition_gate_stale",
            "Material acquisition details changed. Submit a new request.",
        )
    comment = comment.strip()
    if not approved and not comment:
        raise serializers.ValidationError(
            {"comment": "A rejection comment is required."}
        )
    if (
        approved
        and approval.requested_by_id == actor.pk
        and not approval.direct_owner_decision
        and not confirm_self_approval
    ):
        raise serializers.ValidationError(
            {
                "confirm_self_approval": (
                    "Confirm that you are approving your own request."
                )
            }
        )
    approval.status = (
        approval.Status.APPROVED
        if approved
        else approval.Status.REJECTED
    )
    approval.decided_by = actor
    approval.decided_at = timezone.now()
    approval.comment = comment
    approval.self_approval_confirmed = bool(
        approved and approval.requested_by_id == actor.pk
    )
    approval.save(
        update_fields=[
            "status",
            "decided_by",
            "decided_at",
            "comment",
            "self_approval_confirmed",
        ]
    )
    if approved and gate == AcquisitionGateApproval.Gate.TERMINATION:
        acquisition.status = Acquisition.Status.TERMINATED
        acquisition.updated_by = actor
        acquisition.save(update_fields=["status", "updated_by", "updated_at"])
    record_audit(
        organization=acquisition.organization,
        actor=actor,
        event_type=(
            "acquisition.gate_approved"
            if approved
            else "acquisition.gate_rejected"
        ),
        target=approval,
        description=(
            f"{approval.get_gate_display()} "
            f"{'approved' if approved else 'rejected'}."
        ),
        metadata={
            "acquisition_id": str(acquisition.pk),
            "gate": gate,
            "attempt": approval.attempt,
            "direct_owner_decision": direct_owner_decision,
        },
    )
    if not direct_owner_decision:
        transaction.on_commit(lambda: _notify_gate_result(approval))
    return approval


def acquisition_advancement_metadata(opportunity, *, actor):
    try:
        acquisition = Acquisition.objects.select_for_update().get(
            organization=opportunity.organization,
            opportunity=opportunity,
        )
    except Acquisition.DoesNotExist:
        raise ApprovalConflict(
            "acquisition_required",
            "Create the acquisition workspace before advancing.",
        ) from None
    ensure_acquisition_reader(acquisition=acquisition, actor=actor)
    if acquisition.status == Acquisition.Status.ACQUIRED:
        return {
            "acquisition_id": str(acquisition.pk),
            "acquisition_status": acquisition.status,
            "advancement_basis": "property_acquired",
        }
    raise ApprovalConflict(
        "acquisition_not_ready_for_entitlements",
        (
            "Mark the property acquired before advancing to Entitlements, "
            "Design & Approvals. The pre-closing finance policy allows "
            "overlapping financing work; it does not skip lifecycle stages."
        ),
    )


@transaction.atomic
def set_preclosing_finance_policy(*, acquisition, actor, enabled):
    membership = ensure_acquisition_reader(
        acquisition=acquisition,
        actor=actor,
    )
    if membership.role != Membership.Role.OWNER:
        raise PermissionDenied(
            "Only an organization owner can approve this policy."
        )
    organization = acquisition.organization
    organization.allow_preclosing_finance = bool(enabled)
    organization.preclosing_finance_approved_by = actor if enabled else None
    organization.preclosing_finance_approved_at = (
        timezone.now() if enabled else None
    )
    organization.save(
        update_fields=[
            "allow_preclosing_finance",
            "preclosing_finance_approved_by",
            "preclosing_finance_approved_at",
            "updated_at",
        ]
    )
    record_audit(
        organization=organization,
        actor=actor,
        event_type=(
            "acquisition.preclosing_finance_policy_approved"
            if enabled
            else "acquisition.preclosing_finance_policy_revoked"
        ),
        target=acquisition,
        description=(
            "Pre-closing finance work policy approved."
            if enabled
            else "Pre-closing finance work policy revoked."
        ),
        metadata={"enabled": bool(enabled)},
    )
    return organization
