from decimal import Decimal, ROUND_HALF_UP

from django.db.models import (
    Count,
    DecimalField,
    F,
    Prefetch,
    Q,
    Sum,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from .ai_services import ai_usage_summary
from .financial_services import (
    finance_stage_has_effective_scenario_approval,
)
from .models import (
    Approval,
    AuditEvent,
    FinancialScenario,
    Opportunity,
    STAGE_DEFINITIONS,
    StageRecord,
    Task,
)

MONEY_QUANTUM = Decimal("0.01")
MONEY_OUTPUT = DecimalField(max_digits=40, decimal_places=2)
DASHBOARD_LIST_LIMIT = 10


def _money(value):
    return format(
        Decimal(value or 0).quantize(
            MONEY_QUANTUM,
            rounding=ROUND_HALF_UP,
        ),
        "f",
    )


def _sum(queryset, field):
    return queryset.aggregate(
        total=Coalesce(
            Sum(field),
            Decimal("0.00"),
            output_field=MONEY_OUTPUT,
        )
    )["total"]


def _recent_activity(organization, opportunity_lookup):
    """Return audits with an explicit opportunity target or metadata link."""
    if not opportunity_lookup:
        return []
    opportunity_ids = list(opportunity_lookup)
    events = (
        AuditEvent.objects.filter(organization=organization)
        .filter(
            Q(
                object_type="core.opportunity",
                object_id__in=opportunity_ids,
            )
            | Q(metadata__opportunity_id__in=opportunity_ids)
        )
        .select_related("actor")
        .order_by("-occurred_at", "-id")[:DASHBOARD_LIST_LIMIT]
    )
    activity = []
    for event in events:
        opportunity_id = (
            event.object_id
            if event.object_type == "core.opportunity"
            else str(event.metadata.get("opportunity_id") or "")
        )
        opportunity_name = opportunity_lookup.get(opportunity_id)
        if not opportunity_name:
            continue
        activity.append(
            {
                "id": str(event.pk),
                "event_type": event.event_type,
                "description": event.description,
                "actor_email": (
                    event.actor.email if event.actor else None
                ),
                "opportunity_id": opportunity_id,
                "opportunity_name": opportunity_name,
                "occurred_at": event.occurred_at.isoformat(),
            }
        )
    return activity


def _approved_financial_totals(opportunities, organization):
    approval_queryset = Approval.objects.select_related(
        "requested_by",
        "decided_by",
        "staled_by",
        "financial_scenario",
        "ai_analysis",
    ).order_by("-attempt", "-requested_at")
    finance_stage_queryset = (
        StageRecord.objects.filter(sequence=5, is_legacy=False)
        .prefetch_related(
            Prefetch(
                "approvals",
                queryset=approval_queryset,
                to_attr="approval_history",
            )
        )
    )
    candidates = (
        opportunities.filter(
            selected_financial_scenario__status=(
                FinancialScenario.Status.APPROVED
            ),
            selected_financial_scenario__organization=organization,
            selected_financial_scenario__opportunity_id=F("pk"),
        )
        .select_related(
            "parcel",
            "selected_financial_scenario",
        )
        .prefetch_related(
            Prefetch(
                "stages",
                queryset=finance_stage_queryset,
                to_attr="dashboard_finance_stages",
            )
        )
    )

    project_cost = Decimal("0.00")
    projected_profit = Decimal("0.00")
    for opportunity in candidates:
        finance_stages = opportunity.dashboard_finance_stages
        if len(finance_stages) != 1:
            continue
        stage_record = finance_stages[0]
        stage_record.opportunity = opportunity
        approval_history = stage_record.approval_history
        if not approval_history:
            continue
        latest_approval = approval_history[0]
        if (
            latest_approval.organization_id != organization.id
            or latest_approval.opportunity_id != opportunity.id
            or latest_approval.stage_record_id != stage_record.id
        ):
            continue
        if not finance_stage_has_effective_scenario_approval(stage_record):
            continue
        scenario = opportunity.selected_financial_scenario
        project_cost += scenario.total_project_cost
        projected_profit += scenario.projected_profit
    return project_cost, projected_profit


def dashboard_payload(*, organization):
    opportunities = Opportunity.objects.filter(
        organization=organization,
    ).exclude(status=Opportunity.Status.ARCHIVED)
    opportunity_lookup = {
        str(opportunity_id): name
        for opportunity_id, name in opportunities.values_list("id", "name")
    }

    stage_counts = {
        row["current_stage"]: row["count"]
        for row in opportunities.values("current_stage").annotate(
            count=Count("id")
        )
    }
    status_counts = {
        row["status"]: row["count"]
        for row in opportunities.values("status").annotate(
            count=Count("id")
        )
    }

    approved_project_cost, approved_projected_profit = (
        _approved_financial_totals(opportunities, organization)
    )

    pending_approvals = (
        Approval.objects.filter(
            organization=organization,
            opportunity__organization=organization,
            stage_record__opportunity__organization=organization,
            stage_record__opportunity_id=F("opportunity_id"),
            stage_record__status=StageRecord.Status.CURRENT,
            opportunity__current_stage=F("stage_record__sequence"),
            requested_by__membership__organization=organization,
            opportunity__status__in=[
                Opportunity.Status.ACTIVE,
                Opportunity.Status.COMPLETED,
            ],
            status=Approval.Status.REQUESTED,
            stale_at__isnull=True,
        )
        .select_related(
            "opportunity",
            "stage_record",
            "requested_by",
        )
        .order_by("-requested_at", "-id")
    )
    overdue_tasks = (
        Task.objects.filter(
            organization=organization,
            opportunity__organization=organization,
            opportunity__status__in=[
                Opportunity.Status.ACTIVE,
                Opportunity.Status.COMPLETED,
            ],
            due_at__lt=timezone.now(),
        )
        .filter(
            Q(assignee__isnull=True)
            | Q(assignee__organization=organization)
        )
        .exclude(
            status__in=[
                Task.Status.COMPLETED,
                Task.Status.CANCELLED,
            ]
        )
        .select_related("opportunity", "assignee__user")
        .order_by("due_at", "id")
    )
    usage = ai_usage_summary(organization=organization)

    return {
        "summary": {
            "total_opportunities": opportunities.count(),
            "total_asking_price_pipeline": _money(
                _sum(opportunities, "parcel__asking_price")
            ),
            "approved_project_cost": _money(approved_project_cost),
            "approved_projected_profit": _money(approved_projected_profit),
            "pending_approval_count": pending_approvals.count(),
            "overdue_task_count": overdue_tasks.count(),
            "ai_analyses_used": usage["runs_used"],
            "ai_allowance_remaining": usage["runs_remaining"],
        },
        "opportunities_by_stage": [
            {
                "sequence": sequence,
                "key": key,
                "name": name,
                "count": stage_counts.get(sequence, 0),
            }
            for sequence, key, name in STAGE_DEFINITIONS
        ],
        "opportunities_by_status": [
            {
                "status": value,
                "label": label,
                "count": status_counts.get(value, 0),
            }
            for value, label in Opportunity.Status.choices
        ],
        "pending_approvals": [
            {
                "id": str(approval.pk),
                "opportunity_id": str(approval.opportunity_id),
                "opportunity_name": approval.opportunity.name,
                "stage_name": approval.stage_record.name,
                "requested_by_email": approval.requested_by.email,
                "requested_at": approval.requested_at.isoformat(),
            }
            for approval in pending_approvals[:DASHBOARD_LIST_LIMIT]
        ],
        "overdue_tasks": [
            {
                "id": str(task.pk),
                "title": task.title,
                "opportunity_id": str(task.opportunity_id),
                "opportunity_name": task.opportunity.name,
                "assignee_email": (
                    task.assignee.user.email if task.assignee else None
                ),
                "due_at": task.due_at.isoformat(),
                "priority": task.priority,
            }
            for task in overdue_tasks[:DASHBOARD_LIST_LIMIT]
        ],
        "ai_usage": usage,
        "recent_activity": _recent_activity(
            organization,
            opportunity_lookup,
        ),
    }
