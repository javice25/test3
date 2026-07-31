import hashlib
import json
from decimal import Decimal

from django.db import IntegrityError
from django.db.models import Max
from django.utils import timezone
from rest_framework import serializers

from .exceptions import ApprovalConflict
from .models import (
    AIAnalysis,
    Approval,
    FinancialScenario,
    Membership,
    Opportunity,
    StageRecord,
)
from .services import record_audit

APPROVAL_GATE_STAGE_KEYS = frozenset(
    {
        "analyze_with_ai",
        "finance_project",
    }
)

MATERIAL_OPPORTUNITY_FIELDS = ("name", "description")
MATERIAL_PARCEL_FIELDS = (
    "address_line1",
    "address_line2",
    "city",
    "state",
    "postal_code",
    "county",
    "parcel_number",
    "lot_size_acres",
    "asking_price",
    "latitude",
    "longitude",
    "zoning_code",
    "notes",
)


def _json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {
            str(key): _json_value(nested)
            for key, nested in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def approval_material_snapshot(opportunity, stage_record):
    parcel = opportunity.parcel
    snapshot = {
        "schema_version": 1,
        "organization_id": str(opportunity.organization_id),
        "opportunity_id": str(opportunity.pk),
        "opportunity": {
            field: _json_value(getattr(opportunity, field))
            for field in MATERIAL_OPPORTUNITY_FIELDS
        },
        "parcel": {
            field: _json_value(getattr(parcel, field))
            for field in MATERIAL_PARCEL_FIELDS
        },
        "stage": {
            "id": str(stage_record.pk),
            "sequence": stage_record.sequence,
            "key": stage_record.key,
            "data": _json_value(stage_record.data),
        },
    }
    if stage_record.key == "finance_project":
        scenario = opportunity.selected_financial_scenario
        snapshot["financial_scenario"] = (
            {
                "id": str(scenario.pk),
                "lineage_id": str(scenario.lineage_id),
                "version": scenario.version,
                "strategy": scenario.strategy,
                "formula_version": scenario.formula_version,
                "calculation_hash": scenario.calculation_hash,
            }
            if scenario
            else None
        )
    if stage_record.key == "analyze_with_ai":
        analysis = opportunity.selected_ai_analysis
        snapshot["ai_analysis"] = (
            {
                "id": str(analysis.pk),
                "version": analysis.version,
                "provider": analysis.provider,
                "model": analysis.model_name,
                "prompt_version": analysis.prompt_version,
                "schema_version": analysis.schema_version,
                "result_hash": analysis.result_hash,
            }
            if analysis
            else None
        )
    return snapshot


def approval_material_digest(opportunity, stage_record):
    snapshot = approval_material_snapshot(opportunity, stage_record)
    canonical = json.dumps(
        snapshot,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def material_changed_fields(before, after, prefix=""):
    if isinstance(before, dict) and isinstance(after, dict):
        changed = []
        for key in sorted(set(before) | set(after)):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in before or key not in after:
                changed.append(path)
            else:
                changed.extend(
                    material_changed_fields(before[key], after[key], path)
                )
        return changed
    return [] if before == after else [prefix]


def stage_requires_approval(stage_record):
    return stage_record.key in APPROVAL_GATE_STAGE_KEYS


def latest_stage_approval(stage_record, *, for_update=False):
    cached = getattr(stage_record, "approval_history", None)
    if cached is not None and not for_update:
        return cached[0] if cached else None
    queryset = stage_record.approvals.select_related(
        "requested_by",
        "decided_by",
        "staled_by",
        "financial_scenario",
        "ai_analysis",
    )
    if for_update:
        queryset = queryset.select_for_update(of=("self",))
    return queryset.order_by("-attempt", "-requested_at").first()


def stage_approval_state(stage_record):
    if not stage_requires_approval(stage_record):
        return "not_required"
    approval = latest_stage_approval(stage_record)
    return approval.effective_state if approval else "editing"


def selected_completed_ai_analysis(
    opportunity,
    *,
    use_loaded_inputs=False,
):
    from .ai_services import (
        AIAnalysisConflict,
        ai_analysis_matches_current_inputs,
        ai_input_hash,
        build_ai_input_snapshot,
    )

    analysis = opportunity.selected_ai_analysis
    if use_loaded_inputs and analysis:
        try:
            inputs_are_current = (
                analysis.input_hash
                == ai_input_hash(build_ai_input_snapshot(opportunity))
            )
        except AIAnalysisConflict:
            inputs_are_current = False
    else:
        inputs_are_current = bool(
            analysis and ai_analysis_matches_current_inputs(analysis)
        )
    if (
        analysis
        and analysis.organization_id == opportunity.organization_id
        and analysis.opportunity_id == opportunity.id
        and analysis.status == AIAnalysis.Status.COMPLETED
        and analysis.result is not None
        and bool(analysis.result_hash)
        and inputs_are_current
    ):
        return analysis
    return None


def ai_analysis_stage_has_effective_approval(
    stage_record,
    *,
    use_loaded_inputs=False,
):
    opportunity = stage_record.opportunity
    analysis = selected_completed_ai_analysis(
        opportunity,
        use_loaded_inputs=use_loaded_inputs,
    )
    if not analysis:
        return False
    approval = latest_stage_approval(stage_record)
    return bool(
        approval
        and approval.status == Approval.Status.APPROVED
        and not approval.stale_at
        and approval.ai_analysis_id == analysis.id
        and analysis.review_status == AIAnalysis.ReviewStatus.APPROVED
        and approval.material_digest
        == approval_material_digest(opportunity, stage_record)
    )


def _set_analysis_review(
    analysis,
    *,
    review_status,
    actor=None,
    comment="",
    decided=False,
):
    analysis = AIAnalysis.objects.select_for_update().get(pk=analysis.pk)
    analysis.review_status = review_status
    update_fields = ["review_status", "updated_at"]
    if decided:
        analysis.reviewed_by = actor
        analysis.reviewed_at = timezone.now()
        analysis.review_comment = comment.strip()
        update_fields.extend(
            ["reviewed_by", "reviewed_at", "review_comment"]
        )
    else:
        analysis.reviewed_by = None
        analysis.reviewed_at = None
        analysis.review_comment = ""
        update_fields.extend(
            ["reviewed_by", "reviewed_at", "review_comment"]
        )
    analysis.save(update_fields=update_fields)
    return analysis


def ensure_current_gated_stage(opportunity, stage_record):
    if opportunity.status != Opportunity.Status.ACTIVE:
        raise ApprovalConflict(
            "opportunity_not_active",
            "Only active opportunities can use stage approvals.",
        )
    preclosing_finance_overlap = bool(
        stage_record.key == "finance_project"
        and opportunity.current_stage in {3, 4}
        and opportunity.organization.allow_preclosing_finance
        and opportunity.organization.preclosing_finance_approved_by_id
        and opportunity.organization.preclosing_finance_approved_at
    )
    if (
        opportunity.current_stage != stage_record.sequence
        or stage_record.status != StageRecord.Status.CURRENT
    ) and not preclosing_finance_overlap:
        raise ApprovalConflict(
            "stage_not_current",
            (
                "Approvals can only be used for the current stage unless an "
                "Organization Owner has authorized overlapping pre-closing "
                "finance work."
            ),
        )
    if not stage_requires_approval(stage_record):
        raise ApprovalConflict(
            "approval_not_required",
            "This stage does not require approval.",
        )


def mark_approval_stale(
    approval,
    *,
    actor,
    reason,
    changed_fields,
    material_digest_after,
):
    if approval.stale_at or approval.status == Approval.Status.REJECTED:
        return False
    approval.stale_at = timezone.now()
    approval.staled_by = actor
    approval.stale_reason = reason
    approval.save(
        update_fields=["stale_at", "staled_by", "stale_reason"]
    )
    scenario = approval.financial_scenario
    if (
        scenario
        and scenario.status == FinancialScenario.Status.SUBMITTED
    ):
        scenario.status = FinancialScenario.Status.DRAFT
        scenario.submitted_by = None
        scenario.submitted_at = None
        scenario.updated_by = actor
        scenario.save(
            update_fields=[
                "status",
                "submitted_by",
                "submitted_at",
                "updated_by",
                "updated_at",
            ]
        )
        record_audit(
            organization=scenario.organization,
            actor=actor,
            event_type="financial_scenario.reopened",
            target=scenario,
            description=(
                f"{scenario.name} reopened after its submission became stale."
            ),
            metadata={
                "opportunity_id": str(scenario.opportunity_id),
                "approval_id": str(approval.pk),
            },
        )
    analysis = approval.ai_analysis
    if analysis and analysis.review_status in {
        AIAnalysis.ReviewStatus.PENDING_APPROVAL,
        AIAnalysis.ReviewStatus.APPROVED,
    }:
        analysis = AIAnalysis.objects.select_for_update().get(pk=analysis.pk)
        analysis.review_status = AIAnalysis.ReviewStatus.STALE
        analysis.save(
            update_fields=["review_status", "updated_at"],
        )
    record_audit(
        organization=approval.organization,
        actor=actor,
        event_type="approval.stale",
        target=approval,
        description=(
            f"Approval became stale after material changes to "
            f"{approval.stage_record.name}."
        ),
        metadata={
            "approval_id": str(approval.pk),
            "opportunity_id": str(approval.opportunity_id),
            "stage_key": approval.stage_record.key,
            "attempt": approval.attempt,
            "changed_fields": changed_fields,
            "material_digest_before": approval.material_digest,
            "material_digest_after": material_digest_after,
        },
    )
    return True


def stale_material_approvals(
    opportunity,
    *,
    actor,
    changed_fields,
):
    approvals = (
        Approval.objects.select_for_update(of=("self",))
        .filter(
            opportunity=opportunity,
            stale_at__isnull=True,
            status__in=[
                Approval.Status.REQUESTED,
                Approval.Status.APPROVED,
            ],
        )
        .select_related("stage_record")
    )
    staled = []
    for approval in approvals:
        material_digest_after = approval_material_digest(
            opportunity,
            approval.stage_record,
        )
        if mark_approval_stale(
            approval,
            actor=actor,
            reason="Material opportunity, parcel, or stage data changed.",
            changed_fields=changed_fields,
            material_digest_after=material_digest_after,
        ):
            staled.append(approval)
    return staled


def stale_stage_data_approvals(stage_record, *, actor, changed_fields):
    opportunity = stage_record.opportunity
    material_digest_after = approval_material_digest(
        opportunity,
        stage_record,
    )
    approvals = (
        Approval.objects.select_for_update(of=("self",))
        .filter(
            stage_record=stage_record,
            stale_at__isnull=True,
            status__in=[
                Approval.Status.REQUESTED,
                Approval.Status.APPROVED,
            ],
        )
        .select_related("stage_record")
    )
    return [
        approval
        for approval in approvals
        if mark_approval_stale(
            approval,
            actor=actor,
            reason="Material stage data changed.",
            changed_fields=changed_fields,
            material_digest_after=material_digest_after,
        )
    ]


def submit_stage_approval(
    opportunity,
    stage_record,
    *,
    actor,
    financial_scenario=None,
    ai_analysis=None,
    direct_owner_decision=False,
    record_request_event=True,
    notify_owner=True,
):
    ensure_current_gated_stage(opportunity, stage_record)
    try:
        membership = actor.membership
    except Membership.DoesNotExist as exc:
        raise ApprovalConflict(
            "workspace_membership_required",
            "An active workspace membership is required.",
        ) from exc
    if membership.organization_id != opportunity.organization_id:
        raise ApprovalConflict(
            "workspace_membership_required",
            "An active workspace membership is required.",
        )
    if (
        membership.role == Membership.Role.OWNER
        and not direct_owner_decision
    ):
        raise ApprovalConflict(
            "owner_direct_decision_required",
            "Organization Owners approve this decision directly.",
        )
    if (
        direct_owner_decision
        and membership.role != Membership.Role.OWNER
    ):
        raise ApprovalConflict(
            "owner_required",
            "Only an Organization Owner can make a direct decision.",
        )
    if stage_record.key == "finance_project":
        if financial_scenario is None:
            raise ApprovalConflict(
                "financial_scenario_required",
                "Submit the selected financial scenario for approval.",
            )
        if (
            financial_scenario.organization_id
            != opportunity.organization_id
            or financial_scenario.opportunity_id != opportunity.id
            or opportunity.selected_financial_scenario_id
            != financial_scenario.id
        ):
            raise ApprovalConflict(
                "financial_scenario_mismatch",
                "Only this opportunity's selected scenario can be submitted.",
            )
    elif financial_scenario is not None:
        raise ApprovalConflict(
            "financial_scenario_not_allowed",
            "Financial scenarios only apply to Capital Stack & Financing.",
        )
    if stage_record.key == "analyze_with_ai":
        selected_analysis = selected_completed_ai_analysis(opportunity)
        if not selected_analysis:
            raise ApprovalConflict(
                "ai_analysis_required",
                "Run and complete a valid AI analysis before requesting approval.",
            )
        if selected_analysis.review_status == AIAnalysis.ReviewStatus.STALE:
            raise ApprovalConflict(
                "ai_analysis_revision_required",
                "Run a new AI analysis version before requesting approval.",
            )
        if (
            ai_analysis is None
            or ai_analysis.id != selected_analysis.id
            or ai_analysis.organization_id != opportunity.organization_id
            or ai_analysis.opportunity_id != opportunity.id
        ):
            raise ApprovalConflict(
                "ai_analysis_mismatch",
                "Only this opportunity's selected completed analysis can be submitted.",
            )
    elif ai_analysis is not None:
        raise ApprovalConflict(
            "ai_analysis_not_allowed",
            "AI analysis results only apply to Feasibility & Due Diligence.",
        )
    latest = latest_stage_approval(stage_record, for_update=True)
    if latest and not latest.stale_at:
        if latest.status == Approval.Status.REQUESTED:
            raise ApprovalConflict(
                "approval_already_requested",
                "An approval request is already pending for this stage.",
            )
        if latest.status == Approval.Status.APPROVED:
            raise ApprovalConflict(
                "approval_already_approved",
                "This stage already has an effective approval.",
            )

    highest_attempt = (
        stage_record.approvals.aggregate(value=Max("attempt"))["value"] or 0
    )
    try:
        snapshot = approval_material_snapshot(opportunity, stage_record)
        approval = Approval.objects.create(
            organization=opportunity.organization,
            opportunity=opportunity,
            stage_record=stage_record,
            financial_scenario=financial_scenario,
            ai_analysis=ai_analysis,
            attempt=highest_attempt + 1,
            material_snapshot=snapshot,
            material_digest=approval_material_digest(opportunity, stage_record),
            requested_by=actor,
            direct_owner_decision=direct_owner_decision,
        )
    except IntegrityError as exc:
        raise ApprovalConflict(
            "approval_already_requested",
            "Another approval request was submitted for this stage.",
        ) from exc

    if record_request_event:
        record_audit(
            organization=opportunity.organization,
            actor=actor,
            event_type="approval.requested",
            target=approval,
            description=f"Owner review requested for {stage_record.name}.",
            metadata={
                "approval_id": str(approval.pk),
                "opportunity_id": str(opportunity.pk),
                "stage_key": stage_record.key,
                "attempt": approval.attempt,
                "ai_analysis_id": (
                    str(ai_analysis.pk) if ai_analysis else None
                ),
            },
        )
    if ai_analysis:
        _set_analysis_review(
            ai_analysis,
            review_status=AIAnalysis.ReviewStatus.PENDING_APPROVAL,
        )
    if notify_owner:
        from .collaboration_services import (
            schedule_approval_request_notification,
        )

        schedule_approval_request_notification(approval)
    return approval


def latest_requested_approval(opportunity, stage_record):
    ensure_current_gated_stage(opportunity, stage_record)
    approval = latest_stage_approval(stage_record, for_update=True)
    if not approval:
        raise ApprovalConflict(
            "approval_required",
            "Submit this stage for approval first.",
        )
    if approval.stale_at:
        raise ApprovalConflict(
            "approval_stale",
            "This approval is stale. Submit a new approval request.",
        )
    if approval.status != Approval.Status.REQUESTED:
        raise ApprovalConflict(
            "approval_terminal",
            "The latest approval has already been decided.",
        )
    return approval


def ensure_approval_material_current(approval, *, actor):
    current_digest = approval_material_digest(
        approval.opportunity,
        approval.stage_record,
    )
    if current_digest == approval.material_digest:
        return True
    mark_approval_stale(
        approval,
        actor=actor,
        reason="Material data no longer matches the approval request.",
        changed_fields=["material_digest"],
        material_digest_after=current_digest,
    )
    return False


def approve_stage(approval, *, actor, comment, confirm_self_approval):
    is_self_approval = approval.requested_by_id == actor.id
    if (
        is_self_approval
        and not approval.direct_owner_decision
        and not confirm_self_approval
    ):
        raise serializers.ValidationError(
            {
                "confirm_self_approval": (
                    "Explicit confirmation is required to approve your own request."
                )
            }
        )
    approval.status = Approval.Status.APPROVED
    approval.decided_by = actor
    approval.decided_at = timezone.now()
    approval.comment = comment.strip()
    approval.self_approval_confirmed = bool(
        is_self_approval and confirm_self_approval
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
    if approval.ai_analysis:
        _set_analysis_review(
            approval.ai_analysis,
            review_status=AIAnalysis.ReviewStatus.APPROVED,
            actor=actor,
            comment=comment,
            decided=True,
        )
    record_audit(
        organization=approval.organization,
        actor=actor,
        event_type="approval.approved",
        target=approval,
        description=f"{approval.stage_record.name} approved.",
        metadata={
            "approval_id": str(approval.pk),
            "opportunity_id": str(approval.opportunity_id),
            "stage_key": approval.stage_record.key,
            "attempt": approval.attempt,
            "self_approval": is_self_approval,
            "direct_owner_decision": approval.direct_owner_decision,
            "ai_analysis_id": (
                str(approval.ai_analysis_id)
                if approval.ai_analysis_id
                else None
            ),
        },
    )
    from .collaboration_services import schedule_approval_result_notification

    if not approval.direct_owner_decision:
        schedule_approval_result_notification(approval)
    return approval


def direct_approve_stage(
    opportunity,
    stage_record,
    *,
    actor,
    comment,
    confirm_self_approval,
    financial_scenario=None,
    ai_analysis=None,
):
    if not confirm_self_approval:
        raise serializers.ValidationError(
            {
                "confirm_self_approval": (
                    "Confirm that you reviewed the displayed decision snapshot "
                    "and are authorizing this material decision."
                )
            }
        )
    approval = submit_stage_approval(
        opportunity,
        stage_record,
        actor=actor,
        financial_scenario=financial_scenario,
        ai_analysis=ai_analysis,
        direct_owner_decision=True,
        record_request_event=False,
        notify_owner=False,
    )
    return approve_stage(
        approval,
        actor=actor,
        comment=comment,
        confirm_self_approval=True,
    )


def reject_stage(approval, *, actor, comment):
    comment = comment.strip()
    if not comment:
        raise serializers.ValidationError(
            {"comment": "A rejection comment is required."}
        )
    approval.status = Approval.Status.REJECTED
    approval.decided_by = actor
    approval.decided_at = timezone.now()
    approval.comment = comment
    approval.self_approval_confirmed = False
    approval.save(
        update_fields=[
            "status",
            "decided_by",
            "decided_at",
            "comment",
            "self_approval_confirmed",
        ]
    )
    if approval.ai_analysis:
        _set_analysis_review(
            approval.ai_analysis,
            review_status=AIAnalysis.ReviewStatus.REJECTED,
            actor=actor,
            comment=comment,
            decided=True,
        )
    record_audit(
        organization=approval.organization,
        actor=actor,
        event_type="approval.rejected",
        target=approval,
        description=f"{approval.stage_record.name} rejected.",
        metadata={
            "approval_id": str(approval.pk),
            "opportunity_id": str(approval.opportunity_id),
            "stage_key": approval.stage_record.key,
            "attempt": approval.attempt,
            "ai_analysis_id": (
                str(approval.ai_analysis_id)
                if approval.ai_analysis_id
                else None
            ),
        },
    )
    from .collaboration_services import schedule_approval_result_notification

    schedule_approval_result_notification(approval)
    return approval


def approval_for_advance(opportunity, stage_record, *, actor):
    if not stage_requires_approval(stage_record):
        return None, None
    if stage_record.key == "finance_project":
        from .financial_services import effective_finance_approval

        return (
            effective_finance_approval(
                opportunity,
                stage_record,
                actor=actor,
            ),
            None,
        )
    if stage_record.key == "analyze_with_ai":
        analysis = selected_completed_ai_analysis(opportunity)
        if not analysis:
            raise ApprovalConflict(
                "ai_analysis_required",
                "A selected completed AI analysis is required before advancing.",
            )
        approval = latest_stage_approval(stage_record, for_update=True)
        if not approval:
            raise ApprovalConflict(
                "approval_required",
                "Submit the selected AI analysis for approval before advancing.",
            )
        if approval.ai_analysis_id != analysis.id:
            if not approval.stale_at and approval.status in {
                Approval.Status.REQUESTED,
                Approval.Status.APPROVED,
            }:
                mark_approval_stale(
                    approval,
                    actor=actor,
                    reason="The selected AI analysis changed.",
                    changed_fields=["ai_analysis.id"],
                    material_digest_after=approval_material_digest(
                        opportunity,
                        stage_record,
                    ),
                )
            raise ApprovalConflict(
                "approval_stale",
                "The selected analysis does not match this approval.",
            )
    approval = latest_stage_approval(stage_record, for_update=True)
    if not approval:
        raise ApprovalConflict(
            "approval_required",
            "This stage requires approval before it can advance.",
        )
    if approval.stale_at:
        raise ApprovalConflict(
            "approval_stale",
            "This approval is stale. Submit and approve a new request.",
        )
    if approval.status == Approval.Status.REQUESTED:
        raise ApprovalConflict(
            "approval_requested",
            "The approval request is still awaiting an owner decision.",
        )
    if approval.status == Approval.Status.REJECTED:
        raise ApprovalConflict(
            "approval_rejected",
            "The stage was rejected. Submit and approve a new request.",
        )
    if not ensure_approval_material_current(approval, actor=actor):
        return None, {
            "code": "approval_stale",
            "detail": "Material data changed. Submit and approve a new request.",
        }
    if (
        stage_record.key == "analyze_with_ai"
        and analysis.review_status != AIAnalysis.ReviewStatus.APPROVED
    ):
        raise ApprovalConflict(
            "approval_required",
            "The selected analysis requires owner approval.",
        )
    return approval, None
