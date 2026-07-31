import csv
import hashlib
import io
import json
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone as datetime_timezone
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import serializers

from .approval_services import (
    ai_analysis_stage_has_effective_approval,
    latest_stage_approval,
    stage_approval_state,
)
from .exports.pdf import render_pdf_report
from .exports.storage import (
    ExportStorageError,
    ExportStorageNotFound,
    get_export_storage,
)
from .financial_services import (
    INPUT_FIELDS,
    OUTPUT_FIELDS,
    finance_stage_has_effective_scenario_approval,
)
from .job_services import (
    IdempotencyConflict,
    JobStateConflict,
    NonRetryableJobError,
    RetryableJobError,
    cancel_job,
    complete_job,
    create_job,
    enqueue_job,
    normalize_error_code,
    normalize_error_message,
    update_job_progress,
)
from .models import (
    AIAnalysis,
    Acquisition,
    AcquisitionGateApproval,
    Approval,
    Document,
    ExportRecord,
    FinancialScenario,
    Job,
    Membership,
    Opportunity,
    Organization,
    STAGE_DEFINITIONS,
    StageRecord,
    Task,
)
from .opportunity_search import opportunity_search_queryset
from .serializers import effective_opportunity_search_approval_state
from .services import record_audit

EXPORT_MUTATOR_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.TEAM_MEMBER,
}
CSV_FILTER_FIELDS = {
    "q",
    "archive_state",
    "stage",
    "status",
    "strategy",
    "state",
    "county",
    "owner",
    "assigned",
    "approval_state",
    "created_from",
    "created_to",
    "target_from",
    "target_to",
    "ordering",
}
CSV_COLUMNS = (
    "opportunity_id",
    "opportunity_code",
    "opportunity_name",
    "opportunity_status",
    "current_stage",
    "current_stage_name",
    "target_date",
    "parcel_name",
    "street_address",
    "address_line_2",
    "city",
    "state",
    "postal_code",
    "county_or_jurisdiction",
    "apn",
    "lot_size_acres",
    "projected_asking_price_usd",
    "opportunity_owner",
    "assigned_members",
    "selected_strategy",
    "current_stage_approval_state",
    "projected_project_cost_usd",
    "projected_profit_usd",
    "approved_project_cost_usd",
    "approved_projected_profit_usd",
    "realized_project_cost_usd",
    "realized_profit_usd",
    "realized_values_status",
    "created_at",
    "updated_at",
)
CSV_TEXT_COLUMNS = {
    "opportunity_code",
    "opportunity_name",
    "opportunity_status",
    "current_stage_name",
    "parcel_name",
    "street_address",
    "address_line_2",
    "city",
    "state",
    "postal_code",
    "county_or_jurisdiction",
    "apn",
    "opportunity_owner",
    "assigned_members",
    "selected_strategy",
    "current_stage_approval_state",
    "realized_values_status",
}
SPREADSHEET_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
SAFE_IDEMPOTENCY_PATTERN = re.compile(r"^[^\x00-\x1f\x7f]{1,255}$")
STAGE_NAMES = {
    sequence: name
    for sequence, _key, name in STAGE_DEFINITIONS
}


class ExportConflict(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ExportDownload:
    stream: io.BytesIO
    filename: str
    content_type: str
    size_bytes: int


def _json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {
            str(key): _json_value(nested)
            for key, nested in sorted(
                value.items(),
                key=lambda item: str(item[0]),
            )
        }
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item) for item in value]
    return value


def _canonical_json(value):
    return json.dumps(
        _json_value(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )


def _sha256_json(value):
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _active_membership(*, organization, actor):
    if not actor or not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied("Authentication is required.")
    membership = (
        Membership.objects.filter(
            organization=organization,
            user=actor,
            user__is_active=True,
        )
        .select_related("user", "organization")
        .first()
    )
    if not membership:
        raise PermissionDenied("Workspace access was denied.")
    return membership


def ensure_export_creator(*, organization, actor):
    membership = _active_membership(
        organization=organization,
        actor=actor,
    )
    if membership.role not in EXPORT_MUTATOR_ROLES:
        raise PermissionDenied(
            "Viewer accounts cannot create or change exports."
        )
    return membership


def ensure_export_owner(*, organization, actor):
    membership = _active_membership(
        organization=organization,
        actor=actor,
    )
    if membership.role != Membership.Role.OWNER:
        raise PermissionDenied("Only the workspace Owner can approve exports.")
    return membership


def ensure_export_reader(*, export, actor):
    membership = _active_membership(
        organization=export.organization,
        actor=actor,
    )
    if (
        membership.role == Membership.Role.VIEWER
        and not export.is_approved
    ):
        raise PermissionDenied(
            "Viewer accounts can access only Owner-approved exports."
        )
    return membership


def _normalized_idempotency_key(value):
    normalized = str(value or "").strip()
    if not SAFE_IDEMPOTENCY_PATTERN.fullmatch(normalized):
        raise serializers.ValidationError(
            {
                "idempotency_key": (
                    "Provide 1 to 255 printable characters."
                )
            }
        )
    return normalized


def canonical_export_filters(filters):
    if filters in (None, ""):
        source = {}
    elif isinstance(filters, dict):
        source = filters
    else:
        raise serializers.ValidationError(
            {"filters": "Filters must be a JSON object."}
        )
    unexpected = sorted(set(source) - CSV_FILTER_FIELDS)
    if unexpected:
        raise serializers.ValidationError(
            {
                "filters": (
                    "Unsupported export filter"
                    f"{'s' if len(unexpected) != 1 else ''}: "
                    f"{', '.join(unexpected)}."
                )
            }
        )
    canonical = {}
    for key in sorted(CSV_FILTER_FIELDS):
        value = source.get(key)
        if value is None:
            continue
        if isinstance(value, (dict, list, tuple, set, bool)):
            raise serializers.ValidationError(
                {f"filters.{key}": "Use a text value."}
            )
        normalized = str(value).strip()
        if normalized:
            canonical[key] = (
                normalized.upper() if key == "state" else normalized
            )
    canonical["archive_state"] = canonical.get(
        "archive_state",
        "active",
    ).lower()
    canonical["ordering"] = canonical.get(
        "ordering",
        "-updated_at",
    )
    return canonical


def _member_label(membership):
    if not membership:
        return ""
    user = membership.user
    name = " ".join(
        part for part in [user.first_name, user.last_name] if part
    ).strip()
    return f"{name} ({user.email})" if name else user.email


def _effective_search_approval_state(opportunity):
    return effective_opportunity_search_approval_state(opportunity)


def _finance_is_effective(opportunity):
    stages = getattr(opportunity, "search_effective_stage_records", ())
    finance_stage = next(
        (stage for stage in stages if stage.sequence == 5),
        None,
    )
    if not finance_stage:
        return False
    return finance_stage_has_effective_scenario_approval(finance_stage)


def _money(value):
    return "" if value is None else format(value, ".2f")


def _historical_actor_matches_organization(actor, organization_id):
    if actor is None:
        return True
    try:
        membership = actor.membership
    except Membership.DoesNotExist:
        return True
    return membership.organization_id == organization_id


def _validate_opportunity_tenant_graph(
    opportunity,
    *,
    stages,
    assigned_members,
):
    organization_id = opportunity.organization_id
    opportunity_id = opportunity.pk
    selected_resources = (
        opportunity.selected_ai_analysis,
        opportunity.selected_financial_scenario,
    )
    valid = (
        (
            opportunity.owner is None
            or opportunity.owner.organization_id == organization_id
        )
        and all(
            member.organization_id == organization_id
            for member in assigned_members
        )
        and all(
            resource is None
            or (
                resource.organization_id == organization_id
                and resource.opportunity_id == opportunity_id
            )
            for resource in selected_resources
        )
    )
    for stage in stages:
        valid = valid and stage.opportunity_id == opportunity_id
        for approval in getattr(stage, "approval_history", ()):
            valid = valid and (
                approval.organization_id == organization_id
                and approval.opportunity_id == opportunity_id
                and approval.stage_record_id == stage.pk
                and all(
                    _historical_actor_matches_organization(
                        actor,
                        organization_id,
                    )
                    for actor in (
                        approval.requested_by,
                        approval.decided_by,
                        approval.staled_by,
                    )
                )
            )
            for resource in (
                approval.financial_scenario,
                approval.ai_analysis,
            ):
                valid = valid and (
                    resource is None
                    or (
                        resource.organization_id == organization_id
                        and resource.opportunity_id == opportunity_id
                    )
                )
    if not valid:
        raise ExportConflict(
            "invalid_export_tenant_graph",
            "The saved opportunity relationships are invalid.",
        )


def _csv_snapshot_row(opportunity):
    _validate_opportunity_tenant_graph(
        opportunity,
        stages=getattr(
            opportunity,
            "search_effective_stage_records",
            (),
        ),
        assigned_members=getattr(
            opportunity,
            "workspace_assigned_members",
            (),
        ),
    )
    parcel = opportunity.parcel
    scenario = opportunity.selected_financial_scenario
    finance_effective = bool(scenario and _finance_is_effective(opportunity))
    projected_cost = scenario.total_project_cost if scenario else None
    projected_profit = scenario.projected_profit if scenario else None
    assigned = getattr(opportunity, "workspace_assigned_members", ())
    return {
        "opportunity_id": str(opportunity.pk),
        "opportunity_code": opportunity.code,
        "opportunity_name": opportunity.name,
        "opportunity_status": opportunity.get_status_display(),
        "current_stage": str(opportunity.current_stage),
        "current_stage_name": STAGE_NAMES.get(
            opportunity.current_stage,
            f"Stage {opportunity.current_stage}",
        ),
        "target_date": _json_value(opportunity.target_date) or "",
        "parcel_name": parcel.name,
        "street_address": parcel.address_line1,
        "address_line_2": parcel.address_line2,
        "city": parcel.city,
        "state": parcel.state,
        "postal_code": parcel.postal_code,
        "county_or_jurisdiction": parcel.county,
        "apn": parcel.parcel_number,
        "lot_size_acres": (
            format(parcel.lot_size_acres, "f")
            if parcel.lot_size_acres is not None
            else ""
        ),
        "projected_asking_price_usd": _money(parcel.asking_price),
        "opportunity_owner": _member_label(opportunity.owner),
        "assigned_members": "; ".join(
            _member_label(member) for member in assigned
        ),
        "selected_strategy": (
            scenario.get_strategy_display() if scenario else ""
        ),
        "current_stage_approval_state": (
            _effective_search_approval_state(opportunity)
        ),
        "projected_project_cost_usd": _money(projected_cost),
        "projected_profit_usd": _money(projected_profit),
        "approved_project_cost_usd": (
            _money(projected_cost) if finance_effective else ""
        ),
        "approved_projected_profit_usd": (
            _money(projected_profit) if finance_effective else ""
        ),
        "realized_project_cost_usd": "",
        "realized_profit_usd": "",
        "realized_values_status": "Not recorded in Paid Beta",
        "created_at": _json_value(opportunity.created_at),
        "updated_at": _json_value(opportunity.updated_at),
    }


def build_csv_request_snapshot(*, organization, actor, filters):
    canonical_filters = canonical_export_filters(filters)
    queryset = opportunity_search_queryset(
        organization=organization,
        actor=actor,
        params=canonical_filters,
    )
    opportunities = list(
        queryset[: settings.EXPORT_MAX_CSV_ROWS + 1]
    )
    if len(opportunities) > settings.EXPORT_MAX_CSV_ROWS:
        raise ExportConflict(
            "export_row_limit_exceeded",
            (
                "This export exceeds the Paid Beta row limit. "
                "Narrow the search or filters and try again."
            ),
        )
    snapshot = {
        "schema_version": 1,
        "report_version": settings.EXPORT_REPORT_VERSION,
        "generated_at": timezone.now().isoformat(),
        "organization": {
            "id": str(organization.pk),
            "name": organization.name,
            "timezone": organization.timezone_name,
        },
        "filters": canonical_filters,
        "columns": list(CSV_COLUMNS),
        "rows": [
            _json_value(_csv_snapshot_row(opportunity))
            for opportunity in opportunities
        ],
        "row_count": len(opportunities),
    }
    _validate_snapshot_size(snapshot)
    return snapshot


def _loaded_opportunity(*, organization, opportunity_id):
    approval_queryset = Approval.objects.select_related(
        "requested_by__membership",
        "decided_by__membership",
        "staled_by__membership",
        "financial_scenario",
        "ai_analysis",
    ).order_by("-attempt", "-requested_at")
    stage_queryset = StageRecord.objects.filter(
        is_legacy=False,
    ).prefetch_related(
        Prefetch(
            "approvals",
            queryset=approval_queryset,
            to_attr="approval_history",
        )
    )
    assignments = Membership.objects.filter(
        organization=organization,
        user__is_active=True,
    ).select_related("user")
    return (
        Opportunity.objects.filter(
            organization=organization,
            pk=opportunity_id,
        )
        .select_related(
            "organization",
            "organization__preclosing_finance_approved_by",
            "parcel",
            "owner__user",
            "acquisition",
            "selected_ai_analysis",
            "selected_financial_scenario",
        )
        .prefetch_related(
            Prefetch("stages", queryset=stage_queryset),
            "acquisition__contacts",
            "acquisition__checklist_items",
            "acquisition__gate_approvals__requested_by",
            "acquisition__gate_approvals__decided_by",
            Prefetch(
                "assigned_members",
                queryset=assignments,
                to_attr="workspace_assigned_members",
            ),
        )
        .first()
    )


def _approval_snapshot(stage):
    approval = latest_stage_approval(stage)
    effective_state = stage_approval_state(stage)
    if approval and approval.status == Approval.Status.APPROVED:
        if stage.sequence == 2 and not ai_analysis_stage_has_effective_approval(
            stage
        ):
            effective_state = "stale"
        if (
            stage.sequence == 5
            and not finance_stage_has_effective_scenario_approval(stage)
        ):
            effective_state = "stale"
    if not approval:
        return {"effective_state": effective_state}
    return {
        "id": str(approval.pk),
        "attempt": approval.attempt,
        "status": approval.status,
        "effective_state": effective_state,
        "requested_at": _json_value(approval.requested_at),
        "decided_at": _json_value(approval.decided_at),
        "stale_at": _json_value(approval.stale_at),
        "decision_comment": approval.comment,
        "direct_owner_decision": approval.direct_owner_decision,
        "material_snapshot": _json_value(approval.material_snapshot),
        "requested_by": (
            approval.requested_by.email
            if approval.requested_by_id
            else None
        ),
        "decided_by": (
            approval.decided_by.email if approval.decided_by_id else None
        ),
    }


def _scenario_snapshot(scenario):
    if not scenario:
        return None
    return {
        "id": str(scenario.pk),
        "lineage_id": str(scenario.lineage_id),
        "version": scenario.version,
        "name": scenario.name,
        "strategy": scenario.strategy,
        "status": scenario.status,
        "formula_version": scenario.formula_version,
        "calculation_hash": scenario.calculation_hash,
        "created_at": _json_value(scenario.created_at),
        "updated_at": _json_value(scenario.updated_at),
        "submitted_at": _json_value(scenario.submitted_at),
        "approved_at": _json_value(scenario.decided_at),
        "inputs": {
            field: _json_value(getattr(scenario, field))
            for field in INPUT_FIELDS
        },
        "outputs": {
            field: _json_value(getattr(scenario, field))
            for field in OUTPUT_FIELDS
        },
    }


def _analysis_snapshot(analysis):
    if not analysis:
        return None
    return {
        "id": str(analysis.pk),
        "version": analysis.version,
        "status": analysis.status,
        "review_status": analysis.review_status,
        "provider": analysis.provider,
        "model_name": analysis.model_name,
        "prompt_version": analysis.prompt_version,
        "schema_version": analysis.schema_version,
        "completed_at": _json_value(analysis.completed_at),
        "reviewed_at": _json_value(analysis.reviewed_at),
        "result_hash": analysis.result_hash,
        "result": _json_value(analysis.result),
    }


def _acquisition_snapshot(opportunity):
    try:
        acquisition = opportunity.acquisition
    except Acquisition.DoesNotExist:
        return None
    latest_gates = {}
    for approval in acquisition.gate_approvals.all():
        latest_gates.setdefault(
            approval.gate,
            {
                "gate": approval.gate,
                "label": approval.get_gate_display(),
                "attempt": approval.attempt,
                "status": approval.status,
                "effective_state": approval.effective_state,
                "requested_by": approval.requested_by.email,
                "requested_at": _json_value(approval.requested_at),
                "request_comment": approval.request_comment,
                "decided_by": (
                    approval.decided_by.email
                    if approval.decided_by_id
                    else None
                ),
                "decided_at": _json_value(approval.decided_at),
                "comment": approval.comment,
            },
        )
    organization = opportunity.organization
    return {
        "id": str(acquisition.pk),
        "status": acquisition.status,
        "status_label": acquisition.get_status_display(),
        "deal_terms": {
            "initial_offer_amount": _json_value(
                acquisition.initial_offer_amount
            ),
            "accepted_purchase_price": _json_value(
                acquisition.accepted_purchase_price
            ),
            "earnest_money_deposit": _json_value(
                acquisition.earnest_money_deposit
            ),
            "option_extension_fees": _json_value(
                acquisition.option_extension_fees
            ),
            "financing_contingency": acquisition.financing_contingency,
            "inspection_contingency": acquisition.inspection_contingency,
            "entitlement_contingency": acquisition.entitlement_contingency,
            "notes": acquisition.notes,
            "special_terms": acquisition.special_terms,
        },
        "critical_dates": {
            field: _json_value(getattr(acquisition, field))
            for field in (
                "loi_date",
                "contract_execution_date",
                "earnest_money_due_date",
                "due_diligence_deadline",
                "financing_deadline",
                "entitlement_deadline",
                "scheduled_closing_date",
                "actual_closing_date",
            )
        },
        "contacts": [
            {
                "role": contact.role,
                "role_label": contact.get_role_display(),
                "name": contact.name,
                "company": contact.company,
                "email": contact.email,
                "phone": contact.phone,
                "notes": contact.notes,
            }
            for contact in acquisition.contacts.all()
        ],
        "internal_owner": _member_label(opportunity.owner),
        "checklist": [
            {
                "item_type": item.item_type,
                "label": item.get_item_type_display(),
                "status": item.status,
                "status_label": item.get_status_display(),
                "notes": item.notes,
                "completed_at": _json_value(item.completed_at),
            }
            for item in acquisition.checklist_items.all()
        ],
        "gates": [
            latest_gates.get(
                gate,
                {
                    "gate": gate,
                    "label": label,
                    "effective_state": "editing",
                },
            )
            for gate, label in AcquisitionGateApproval.Gate.choices
        ],
        "preclosing_finance_policy": {
            "enabled": organization.allow_preclosing_finance,
            "approved_by": (
                organization.preclosing_finance_approved_by.email
                if organization.preclosing_finance_approved_by_id
                else None
            ),
            "approved_at": _json_value(
                organization.preclosing_finance_approved_at
            ),
        },
        "created_at": _json_value(acquisition.created_at),
        "updated_at": _json_value(acquisition.updated_at),
    }


def build_pdf_request_snapshot(
    *,
    organization,
    opportunity_id,
    export_type,
):
    opportunity = _loaded_opportunity(
        organization=organization,
        opportunity_id=opportunity_id,
    )
    if not opportunity:
        raise serializers.ValidationError(
            {"opportunity": "Choose an opportunity in this workspace."}
        )
    stages = list(opportunity.stages.all())
    _validate_opportunity_tenant_graph(
        opportunity,
        stages=stages,
        assigned_members=opportunity.workspace_assigned_members,
    )
    finance_stage = next(
        (stage for stage in stages if stage.sequence == 5),
        None,
    )
    finance_effective = bool(
        finance_stage
        and finance_stage_has_effective_scenario_approval(finance_stage)
    )
    analysis = opportunity.selected_ai_analysis
    if (
        export_type == ExportRecord.Type.AI_ANALYSIS
        and (
            not analysis
            or analysis.status != AIAnalysis.Status.COMPLETED
            or not analysis.result
        )
    ):
        raise ExportConflict(
            "completed_ai_analysis_required",
            "Select a completed AI analysis before creating this report.",
        )
    if (
        export_type
        == ExportRecord.Type.APPROVED_FINANCIAL_SCENARIO
        and not finance_effective
    ):
        raise ExportConflict(
            "approved_financial_scenario_required",
            (
                "A current Owner-approved financial scenario is required "
                "for this report."
            ),
        )
    parcel = opportunity.parcel
    task_counts = Task.objects.filter(
        organization=organization,
        opportunity=opportunity,
    ).aggregate(
        open=Count(
            "id",
            filter=Q(
                status__in=[
                    Task.Status.OPEN,
                    Task.Status.IN_PROGRESS,
                    Task.Status.BLOCKED,
                ]
            ),
        ),
        completed=Count(
            "id",
            filter=Q(status=Task.Status.COMPLETED),
        ),
        overdue=Count(
            "id",
            filter=Q(
                due_at__lt=timezone.now(),
                status__in=[
                    Task.Status.OPEN,
                    Task.Status.IN_PROGRESS,
                    Task.Status.BLOCKED,
                ],
            ),
        ),
    )
    document_counts = Document.objects.filter(
        organization=organization,
        opportunity=opportunity,
        is_current=True,
        archived_at__isnull=True,
    ).aggregate(
        clean=Count(
            "id",
            filter=Q(scan_status=Document.ScanStatus.CLEAN),
        ),
        pending=Count(
            "id",
            filter=Q(
                scan_status__in=[
                    Document.ScanStatus.PENDING,
                    Document.ScanStatus.SCANNING,
                ]
            ),
        ),
        blocked=Count(
            "id",
            filter=Q(
                scan_status__in=[
                    Document.ScanStatus.INFECTED,
                    Document.ScanStatus.FAILED,
                ]
            ),
        ),
    )
    current_stage_name = next(
        (
            stage.name
            for stage in stages
            if stage.sequence == opportunity.current_stage
        ),
        f"Stage {opportunity.current_stage}",
    )
    snapshot = {
        "schema_version": 1,
        "report_version": settings.EXPORT_REPORT_VERSION,
        "generated_at": timezone.now().isoformat(),
        "organization": {
            "id": str(organization.pk),
            "name": organization.name,
            "timezone": organization.timezone_name,
        },
        "opportunity": {
            "id": str(opportunity.pk),
            "code": opportunity.code,
            "name": opportunity.name,
            "description": opportunity.description,
            "status": opportunity.status,
            "current_stage": opportunity.current_stage,
            "current_stage_name": current_stage_name,
            "current_stage_label": (
                f"{opportunity.current_stage}. {current_stage_name}"
            ),
            "target_date": _json_value(opportunity.target_date),
            "owner": _member_label(opportunity.owner),
            "assigned_members": [
                _member_label(member)
                for member in opportunity.workspace_assigned_members
            ],
            "created_at": _json_value(opportunity.created_at),
            "updated_at": _json_value(opportunity.updated_at),
        },
        "parcel": {
            "id": str(parcel.pk),
            "name": parcel.name,
            "address_line1": parcel.address_line1,
            "address_line2": parcel.address_line2,
            "city": parcel.city,
            "state": parcel.state,
            "postal_code": parcel.postal_code,
            "county": parcel.county,
            "parcel_number": parcel.parcel_number,
            "lot_size_acres": _json_value(parcel.lot_size_acres),
            "asking_price": _json_value(parcel.asking_price),
            "zoning_code": parcel.zoning_code,
            "notes": parcel.notes,
        },
        "stages": [
            {
                "id": str(stage.pk),
                "sequence": stage.sequence,
                "key": stage.key,
                "name": stage.name,
                "status": stage.status,
                "data": _json_value(stage.data),
                "reached_at": _json_value(stage.reached_at),
                "completed_at": _json_value(stage.completed_at),
                "approval": _approval_snapshot(stage),
            }
            for stage in stages
        ],
        "selected_ai_analysis": _analysis_snapshot(analysis),
        "selected_financial_scenario": _scenario_snapshot(
            opportunity.selected_financial_scenario
        ),
        "acquisition": _acquisition_snapshot(opportunity),
        "finance_approval_effective": finance_effective,
        "tasks": _json_value(task_counts),
        "documents": _json_value(document_counts),
        "value_basis": {
            "projected": (
                "Planning assumptions that are not approvals or results."
            ),
            "approved_projected": (
                "Projected values from a current Owner-approved scenario."
            ),
            "realized": "Not recorded in the Paid Beta.",
        },
    }
    _validate_snapshot_size(snapshot)
    return snapshot


def _validate_snapshot_size(snapshot):
    size = len(_canonical_json(snapshot).encode("utf-8"))
    if size > settings.EXPORT_MAX_SNAPSHOT_BYTES:
        raise ExportConflict(
            "export_snapshot_too_large",
            (
                "The report contains too much saved data for one Paid Beta "
                "export. Narrow the scope and try again."
            ),
        )


def _request_identity(
    *,
    export_type,
    opportunity_id,
    filters,
    retry_of_id=None,
):
    return {
        "export_type": export_type,
        "filters": filters or {},
        "opportunity_id": (
            str(opportunity_id) if opportunity_id else None
        ),
        "report_version": settings.EXPORT_REPORT_VERSION,
        "retry_of_id": str(retry_of_id) if retry_of_id else None,
        "version": 1,
    }


def _job_type_for_export(export_type):
    return (
        Job.Type.CSV_EXPORT
        if export_type == ExportRecord.Type.OPPORTUNITY_CSV
        else Job.Type.PDF_GENERATION
    )


def _job_idempotency_key(export_id):
    return f"export:{export_id}"


def create_export(
    *,
    organization,
    actor,
    export_type,
    idempotency_key,
    opportunity_id=None,
    filters=None,
    enqueue=True,
):
    ensure_export_creator(organization=organization, actor=actor)
    normalized_key = _normalized_idempotency_key(idempotency_key)
    if export_type not in ExportRecord.Type.values:
        raise serializers.ValidationError(
            {"export_type": "Select a valid export type."}
        )
    if export_type == ExportRecord.Type.OPPORTUNITY_CSV:
        if opportunity_id:
            raise serializers.ValidationError(
                {
                    "opportunity": (
                        "Workspace opportunity CSV exports do not accept "
                        "one opportunity."
                    )
                }
            )
        canonical_filters = canonical_export_filters(filters)
    else:
        if not opportunity_id:
            raise serializers.ValidationError(
                {"opportunity": "Choose an opportunity."}
            )
        if filters not in (None, {}, ""):
            raise serializers.ValidationError(
                {"filters": "PDF reports do not accept search filters."}
            )
        canonical_filters = {}

    identity = _request_identity(
        export_type=export_type,
        opportunity_id=opportunity_id,
        filters=canonical_filters,
    )
    fingerprint = _sha256_json(identity)
    with transaction.atomic():
        locked_organization = Organization.objects.select_for_update().get(
            pk=organization.pk
        )
        existing = ExportRecord.objects.filter(
            organization=locked_organization,
            idempotency_key=normalized_key,
        ).first()
        if existing:
            if existing.request_fingerprint != fingerprint:
                raise IdempotencyConflict()
            return existing, False

        if export_type == ExportRecord.Type.OPPORTUNITY_CSV:
            snapshot = build_csv_request_snapshot(
                organization=locked_organization,
                actor=actor,
                filters=canonical_filters,
            )
            opportunity = None
            file_format = ExportRecord.FileFormat.CSV
        else:
            snapshot = build_pdf_request_snapshot(
                organization=locked_organization,
                opportunity_id=opportunity_id,
                export_type=export_type,
            )
            opportunity = Opportunity.objects.get(
                organization=locked_organization,
                pk=opportunity_id,
            )
            file_format = ExportRecord.FileFormat.PDF

        export_id = uuid.uuid4()
        job, _ = create_job(
            organization=locked_organization,
            actor=actor,
            job_type=_job_type_for_export(export_type),
            idempotency_key=_job_idempotency_key(export_id),
            related_resource_type="export",
            related_resource_id=str(export_id),
            enqueue=False,
        )
        export = ExportRecord.objects.create(
            id=export_id,
            organization=locked_organization,
            opportunity=opportunity,
            job=job,
            export_type=export_type,
            file_format=file_format,
            requested_by=actor,
            idempotency_key=normalized_key,
            request_fingerprint=fingerprint,
            request_snapshot=snapshot,
            report_version=settings.EXPORT_REPORT_VERSION,
        )
        record_audit(
            organization=locked_organization,
            actor=actor,
            event_type="export.created",
            target=export,
            description=f"{export.get_export_type_display()} export created.",
            metadata={
                "export_type": export.export_type,
                "file_format": export.file_format,
                "opportunity_id": (
                    str(export.opportunity_id)
                    if export.opportunity_id
                    else None
                ),
                "status": export.status,
            },
        )
        if enqueue:
            enqueue_job(job)
    export.refresh_from_db()
    return export, True


def retry_export(
    *,
    export,
    actor,
    idempotency_key,
    enqueue=True,
):
    ensure_export_creator(organization=export.organization, actor=actor)
    normalized_key = _normalized_idempotency_key(idempotency_key)
    if (
        export.status
        not in {
            ExportRecord.Status.FAILED,
            ExportRecord.Status.CANCELLED,
            ExportRecord.Status.EXPIRED,
        }
        and not export.is_expired
    ):
        raise ExportConflict(
            "export_not_retryable",
            "Only failed, cancelled, or expired exports can be retried.",
        )
    identity = _request_identity(
        export_type=export.export_type,
        opportunity_id=export.opportunity_id,
        filters=export.request_snapshot.get("filters", {}),
        retry_of_id=export.pk,
    )
    fingerprint = _sha256_json(identity)
    with transaction.atomic():
        locked_organization = Organization.objects.select_for_update().get(
            pk=export.organization_id
        )
        existing = ExportRecord.objects.filter(
            organization=locked_organization,
            idempotency_key=normalized_key,
        ).first()
        if existing:
            if existing.request_fingerprint != fingerprint:
                raise IdempotencyConflict()
            return existing, False
        source = ExportRecord.objects.select_for_update().get(
            organization=locked_organization,
            pk=export.pk,
        )
        export_id = uuid.uuid4()
        job, _ = create_job(
            organization=locked_organization,
            actor=actor,
            job_type=_job_type_for_export(source.export_type),
            idempotency_key=_job_idempotency_key(export_id),
            related_resource_type="export",
            related_resource_id=str(export_id),
            enqueue=False,
        )
        retried = ExportRecord.objects.create(
            id=export_id,
            organization=locked_organization,
            opportunity=source.opportunity,
            job=job,
            retry_of=source,
            export_type=source.export_type,
            file_format=source.file_format,
            requested_by=actor,
            idempotency_key=normalized_key,
            request_fingerprint=fingerprint,
            request_snapshot=source.request_snapshot,
            report_version=source.report_version,
        )
        record_audit(
            organization=locked_organization,
            actor=actor,
            event_type="export.created",
            target=retried,
            description=f"{retried.get_export_type_display()} retry created.",
            metadata={
                "export_type": retried.export_type,
                "opportunity_id": (
                    str(retried.opportunity_id)
                    if retried.opportunity_id
                    else None
                ),
                "retry_of_id": str(source.pk),
                "status": retried.status,
            },
        )
        record_audit(
            organization=locked_organization,
            actor=actor,
            event_type="export.retry_created",
            target=retried,
            description="A new export retry preserved the prior record.",
            metadata={"retry_of_id": str(source.pk)},
        )
        if enqueue:
            enqueue_job(job)
    retried.refresh_from_db()
    return retried, True


def _spreadsheet_safe(value):
    text = "" if value is None else str(value)
    text = text.replace("\x00", "\uFFFD")
    if text.startswith(SPREADSHEET_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def generate_csv_bytes(snapshot):
    columns = snapshot.get("columns")
    rows = snapshot.get("rows")
    if columns != list(CSV_COLUMNS) or not isinstance(rows, list):
        raise ValueError("Invalid CSV export snapshot.")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=list(CSV_COLUMNS),
        extrasaction="raise",
        lineterminator="\r\n",
    )
    writer.writeheader()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid CSV export row.")
        writer.writerow(
            {
                column: (
                    _spreadsheet_safe(row.get(column))
                    if column in CSV_TEXT_COLUMNS
                    else ("" if row.get(column) is None else row.get(column))
                )
                for column in CSV_COLUMNS
            }
        )
    return ("\ufeff" + output.getvalue()).encode("utf-8")


def _safe_filename_component(value, fallback):
    normalized = slugify(str(value or ""), allow_unicode=False)
    return (normalized or fallback)[:80]


def _export_filename(export):
    timestamp = export.created_at.astimezone(
        datetime_timezone.utc
    ).strftime("%Y%m%d-%H%M%S")
    if export.export_type == ExportRecord.Type.OPPORTUNITY_CSV:
        return f"buildsight-opportunities-{timestamp}.csv"
    opportunity = export.request_snapshot["opportunity"]
    code = _safe_filename_component(opportunity.get("code"), "opportunity")
    report = _safe_filename_component(export.export_type, "report")
    return f"{code}-{report}-{timestamp}.pdf"


def _storage_key(export):
    random_token = secrets.token_hex(24)
    return (
        f"organizations/{export.organization_id}/exports/"
        f"{random_token}.{export.file_format}"
    )


def _export_for_job(job):
    try:
        export = ExportRecord.objects.select_related(
            "organization",
            "opportunity",
            "requested_by",
        ).get(job=job)
    except ExportRecord.DoesNotExist as exc:
        raise NonRetryableJobError(
            "export_not_found",
            "The export request could not be found.",
        ) from exc
    expected_job_type = _job_type_for_export(export.export_type)
    if (
        job.organization_id != export.organization_id
        or job.job_type != expected_job_type
        or job.related_resource_type != "export"
        or job.related_resource_id != str(export.pk)
    ):
        raise NonRetryableJobError(
            "invalid_export_job",
            "The export background job is invalid.",
        )
    return export


def _transition_export_running(job):
    with transaction.atomic():
        locked_job = Job.objects.select_for_update().get(pk=job.pk)
        export = ExportRecord.objects.select_for_update().get(job=locked_job)
        if locked_job.status == Job.Status.CANCELLED:
            return export
        if export.status == ExportRecord.Status.COMPLETED:
            return export
        if (
            locked_job.status != Job.Status.RUNNING
            or export.status != ExportRecord.Status.QUEUED
        ):
            raise NonRetryableJobError(
                "invalid_export_state",
                "The export is not in a valid state.",
            )
        export.status = ExportRecord.Status.RUNNING
        export.started_at = export.started_at or timezone.now()
        export.safe_error_code = ""
        export.safe_error_message = ""
        export.save(
            update_fields=[
                "status",
                "started_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        return export


def execute_export_job(job):
    export = _export_for_job(job)
    export = _transition_export_running(job)
    if export.status != ExportRecord.Status.RUNNING:
        return export
    update_job_progress(job.pk, 15)
    try:
        if export.file_format == ExportRecord.FileFormat.CSV:
            content = generate_csv_bytes(export.request_snapshot)
            content_type = "text/csv; charset=utf-8"
        else:
            content = render_pdf_report(
                export.export_type,
                export.request_snapshot,
            )
            content_type = "application/pdf"
    except (KeyError, TypeError, ValueError) as exc:
        raise NonRetryableJobError(
            "invalid_export_snapshot",
            "The saved export data is invalid.",
        ) from exc
    except Exception as exc:
        raise NonRetryableJobError(
            "report_generation_failed",
            "The report could not be generated.",
        ) from exc
    if not content or len(content) > settings.EXPORT_MAX_FILE_BYTES:
        raise NonRetryableJobError(
            "export_file_size_invalid",
            "The generated export exceeds the supported size.",
        )
    update_job_progress(job.pk, 75)
    storage = get_export_storage()
    storage_key = _storage_key(export)
    try:
        storage.save(storage_key, content)
    except ExportStorageError as exc:
        raise RetryableJobError(
            "export_storage_unavailable",
            "Private export storage is temporarily unavailable.",
        ) from exc
    update_job_progress(job.pk, 90)
    checksum = hashlib.sha256(content).hexdigest()
    filename = _export_filename(export)
    try:
        with transaction.atomic():
            locked_job = Job.objects.select_for_update().get(pk=job.pk)
            export = ExportRecord.objects.select_for_update().get(
                pk=export.pk
            )
            if (
                locked_job.status == Job.Status.CANCELLED
                or export.status == ExportRecord.Status.CANCELLED
            ):
                storage.cleanup_unreferenced(storage_key)
                return export
            if (
                locked_job.status != Job.Status.RUNNING
                or export.status != ExportRecord.Status.RUNNING
            ):
                storage.cleanup_unreferenced(storage_key)
                raise NonRetryableJobError(
                    "invalid_export_completion_state",
                    "The export could not be finalized.",
                )
            now = timezone.now()
            export.status = ExportRecord.Status.COMPLETED
            export.filename = filename
            export.content_type = content_type
            export.size_bytes = len(content)
            export.sha256 = checksum
            export.storage_key = storage_key
            export.completed_at = now
            export.expires_at = now + timedelta(
                days=settings.EXPORT_RETENTION_DAYS
            )
            export.safe_error_code = ""
            export.safe_error_message = ""
            export.save(
                update_fields=[
                    "status",
                    "filename",
                    "content_type",
                    "size_bytes",
                    "sha256",
                    "storage_key",
                    "completed_at",
                    "expires_at",
                    "safe_error_code",
                    "safe_error_message",
                    "updated_at",
                ]
            )
            record_audit(
                organization=export.organization,
                actor=None,
                event_type="export.completed",
                target=export,
                description=(
                    f"{export.get_export_type_display()} export completed."
                ),
                metadata={
                    "export_type": export.export_type,
                    "file_format": export.file_format,
                    "size_bytes": export.size_bytes,
                },
            )
            complete_job(locked_job.pk)
            return export
    except Exception:
        try:
            storage.cleanup_unreferenced(storage_key)
        except ExportStorageError:
            pass
        raise


def fail_export_for_job(*, job, code, message, actor=None):
    with transaction.atomic():
        try:
            export = ExportRecord.objects.select_for_update().get(job=job)
        except ExportRecord.DoesNotExist:
            return None
        if export.status in {
            ExportRecord.Status.COMPLETED,
            ExportRecord.Status.FAILED,
            ExportRecord.Status.CANCELLED,
            ExportRecord.Status.EXPIRED,
        }:
            return export
        export.status = ExportRecord.Status.FAILED
        export.failed_at = timezone.now()
        export.safe_error_code = normalize_error_code(code)
        export.safe_error_message = normalize_error_message(message)
        export.save(
            update_fields=[
                "status",
                "failed_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=export.organization,
            actor=actor,
            event_type="export.failed",
            target=export,
            description=f"{export.get_export_type_display()} export failed.",
            metadata={
                "error_code": export.safe_error_code,
                "export_type": export.export_type,
            },
        )
        return export


def sync_export_retry(*, job, code, message):
    with transaction.atomic():
        try:
            export = ExportRecord.objects.select_for_update().get(job=job)
        except ExportRecord.DoesNotExist:
            return None
        if export.status != ExportRecord.Status.RUNNING:
            return export
        export.status = ExportRecord.Status.QUEUED
        export.safe_error_code = normalize_error_code(code)
        export.safe_error_message = normalize_error_message(message)
        export.save(
            update_fields=[
                "status",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=export.organization,
            actor=None,
            event_type="export.retry",
            target=export,
            description="Export job queued for a bounded automatic retry.",
            metadata={
                "attempt": job.attempts,
                "error_code": export.safe_error_code,
            },
        )
        return export


def cancel_export_for_job(*, job, actor):
    with transaction.atomic():
        try:
            export = ExportRecord.objects.select_for_update().get(job=job)
        except ExportRecord.DoesNotExist:
            return None
        if export.status == ExportRecord.Status.CANCELLED:
            return export
        if export.status in {
            ExportRecord.Status.COMPLETED,
            ExportRecord.Status.FAILED,
            ExportRecord.Status.EXPIRED,
        }:
            raise JobStateConflict(
                "job_not_cancellable",
                "Completed or failed exports cannot be cancelled.",
            )
        export.status = ExportRecord.Status.CANCELLED
        export.cancelled_at = timezone.now()
        export.safe_error_code = "export_cancelled"
        export.safe_error_message = "The export was cancelled."
        export.save(
            update_fields=[
                "status",
                "cancelled_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=export.organization,
            actor=actor,
            event_type="export.cancelled",
            target=export,
            description=f"{export.get_export_type_display()} export cancelled.",
            metadata={"export_type": export.export_type},
        )
        return export


def cancel_export(*, export, actor):
    ensure_export_creator(organization=export.organization, actor=actor)
    if not export.job_id:
        raise ExportConflict(
            "export_not_cancellable",
            "This export no longer has an active background job.",
        )
    return cancel_job(job=export.job, actor=actor)


def approve_export(*, export, actor):
    ensure_export_owner(organization=export.organization, actor=actor)
    with transaction.atomic():
        export = ExportRecord.objects.select_for_update().get(pk=export.pk)
        if export.is_approved:
            return export, False
        if (
            export.status != ExportRecord.Status.COMPLETED
            or not export.is_downloadable
        ):
            raise ExportConflict(
                "export_not_approvable",
                "Only a completed, unexpired export can be approved.",
            )
        export.approved_by = actor
        export.approved_at = timezone.now()
        export.save(
            update_fields=[
                "approved_by",
                "approved_at",
                "updated_at",
            ]
        )
        record_audit(
            organization=export.organization,
            actor=actor,
            event_type="export.approved",
            target=export,
            description="Export approved for Viewer access.",
            metadata={"export_type": export.export_type},
        )
        return export, True


def _mark_expired(export, *, storage):
    with transaction.atomic():
        locked = ExportRecord.objects.select_for_update().get(pk=export.pk)
        if locked.status == ExportRecord.Status.EXPIRED:
            return locked, False
        if (
            locked.status != ExportRecord.Status.COMPLETED
            or not locked.expires_at
            or locked.expires_at > timezone.now()
        ):
            return locked, False
        storage_key = locked.storage_key
        if storage_key:
            storage.cleanup_unreferenced(storage_key)
        locked.status = ExportRecord.Status.EXPIRED
        locked.storage_key = None
        locked.expired_at = timezone.now()
        locked.save(
            update_fields=[
                "status",
                "storage_key",
                "expired_at",
                "updated_at",
            ]
        )
        record_audit(
            organization=locked.organization,
            actor=None,
            event_type="export.expired",
            target=locked,
            description="Expired export artifact removed from private storage.",
            metadata={"export_type": locked.export_type},
        )
        return locked, True


def cleanup_expired_export_artifacts():
    storage = get_export_storage()
    candidate_ids = list(
        ExportRecord.objects.filter(
            status=ExportRecord.Status.COMPLETED,
            expires_at__lte=timezone.now(),
        )
        .order_by("expires_at", "pk")
        .values_list("pk", flat=True)[: settings.EXPORT_CLEANUP_BATCH_SIZE]
    )
    expired_count = 0
    failed_count = 0
    for export_id in candidate_ids:
        export = ExportRecord.objects.get(pk=export_id)
        try:
            _, expired = _mark_expired(export, storage=storage)
        except ExportStorageError:
            failed_count += 1
            continue
        expired_count += int(expired)
    return {
        "status": "completed",
        "exports_expired": expired_count,
        "cleanup_failures": failed_count,
    }


def _read_verified_export(export):
    storage = get_export_storage()
    try:
        with storage.open(export.storage_key) as stored:
            content = stored.read(settings.EXPORT_MAX_FILE_BYTES + 1)
    except (ExportStorageNotFound, ExportStorageError, OSError) as exc:
        raise ExportConflict(
            "export_file_unavailable",
            "The generated export file is unavailable.",
        ) from exc
    if (
        len(content) != export.size_bytes
        or len(content) > settings.EXPORT_MAX_FILE_BYTES
        or hashlib.sha256(content).hexdigest() != export.sha256
    ):
        raise ExportConflict(
            "export_integrity_failed",
            "The generated export file failed its integrity check.",
        )
    return content


def open_export(*, export, actor):
    ensure_export_reader(export=export, actor=actor)
    if (
        export.status == ExportRecord.Status.COMPLETED
        and export.expires_at
        and export.expires_at <= timezone.now()
    ):
        try:
            export, _ = _mark_expired(
                export,
                storage=get_export_storage(),
            )
        except ExportStorageError as exc:
            raise ExportConflict(
                "export_expiry_cleanup_failed",
                "The expired export is unavailable while cleanup completes.",
            ) from exc
    if not export.is_downloadable:
        raise ExportConflict(
            "export_not_downloadable",
            "Only a completed, unexpired export can be downloaded.",
        )
    content = _read_verified_export(export)
    with transaction.atomic():
        locked = ExportRecord.objects.select_for_update().get(pk=export.pk)
        if not locked.is_downloadable:
            raise ExportConflict(
                "export_not_downloadable",
                "Only a completed, unexpired export can be downloaded.",
            )
        locked.last_downloaded_at = timezone.now()
        locked.save(
            update_fields=["last_downloaded_at", "updated_at"]
        )
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="export.downloaded",
            target=locked,
            description=f"{locked.get_export_type_display()} export downloaded.",
            metadata={
                "export_type": locked.export_type,
                "file_format": locked.file_format,
            },
        )
    return ExportDownload(
        stream=io.BytesIO(content),
        filename=export.filename,
        content_type=export.content_type,
        size_bytes=export.size_bytes,
    )
