from datetime import (
    date,
    datetime,
    time,
    timedelta,
    timezone as datetime_timezone,
)
from zoneinfo import ZoneInfo

from django.db.models import (
    Case,
    CharField,
    Exists,
    F,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Concat, Lower
from rest_framework import serializers

from .approval_services import APPROVAL_GATE_STAGE_KEYS
from .models import (
    Approval,
    AuditEvent,
    FinancialScenario,
    Membership,
    Opportunity,
    OpportunityAssignment,
    STAGE_DEFINITIONS,
    StageRecord,
)
from .serializers import (
    US_STATE_CODES,
    effective_opportunity_search_approval_state,
)

APPROVAL_GATE_SEQUENCES = {
    sequence
    for sequence, key, _name in STAGE_DEFINITIONS
    if key in APPROVAL_GATE_STAGE_KEYS
}
APPROVAL_STATES = {
    "not_required",
    "editing",
    "requested",
    "approved",
    "rejected",
    "stale",
}
ARCHIVE_STATES = {"active", "archived", "all"}
ORDERING_FIELDS = {
    "name",
    "asking_price",
    "created_at",
    "updated_at",
    "current_stage",
    "target_date",
}


def _choice(params, key, choices):
    value = params.get(key, "").strip().lower()
    if value and value not in choices:
        labels = ", ".join(sorted(choices))
        raise serializers.ValidationError(
            {key: f"Choose one of: {labels}."}
        )
    return value


def _date(params, key):
    value = params.get(key, "").strip()
    if not value:
        return None
    try:
        return serializers.DateField().run_validation(value)
    except serializers.ValidationError:
        raise serializers.ValidationError(
            {key: "Enter a valid date in YYYY-MM-DD format."}
        ) from None


def _workspace_day_start_utc(day, organization, *, field):
    try:
        local_midnight = datetime.combine(
            day,
            time.min,
            tzinfo=ZoneInfo(organization.timezone_name),
        )
        return local_midnight.astimezone(datetime_timezone.utc)
    except (OverflowError, ValueError):
        raise serializers.ValidationError(
            {field: "Date is outside the supported time-zone range."}
        ) from None


def _audit_invalid_member_filter(*, organization, actor, field):
    AuditEvent.objects.create(
        organization=organization,
        actor=actor,
        event_type="opportunity.filter_blocked",
        object_type="core.opportunity",
        object_id="filter",
        description="Blocked an invalid workspace-member filter.",
        metadata={
            "filter": field,
            "reason": "invalid_workspace_member",
        },
    )


def _membership_filter(*, params, key, organization, actor):
    value = params.get(key, "").strip()
    if not value:
        return None
    try:
        membership_id = serializers.UUIDField().run_validation(value)
    except serializers.ValidationError:
        raise serializers.ValidationError(
            {key: "Choose an active workspace member."}
        ) from None
    membership = (
        Membership.objects.filter(
            pk=membership_id,
            organization=organization,
            user__is_active=True,
        )
        .select_related("user")
        .first()
    )
    if not membership:
        if Membership.objects.filter(pk=membership_id).exclude(
            organization=organization,
        ).exists():
            _audit_invalid_member_filter(
                organization=organization,
                actor=actor,
                field=key,
            )
        raise serializers.ValidationError(
            {key: "Choose an active workspace member."}
        )
    return membership


def _approval_annotations(queryset, organization):
    latest_approval = Approval.objects.filter(
        organization=organization,
        opportunity_id=OuterRef("pk"),
        opportunity__organization=organization,
        stage_record__opportunity_id=OuterRef("pk"),
        stage_record__opportunity__organization=organization,
        stage_record__sequence=OuterRef("current_stage"),
    ).order_by("-attempt", "-requested_at")
    return queryset.annotate(
        search_approval_status=Subquery(
            latest_approval.values("status")[:1]
        ),
        search_approval_stale_at=Subquery(
            latest_approval.values("stale_at")[:1]
        ),
    ).annotate(
        search_approval_state=Case(
            When(
                current_stage__in=APPROVAL_GATE_SEQUENCES,
                search_approval_stale_at__isnull=False,
                then=Value("stale"),
            ),
            When(
                current_stage__in=APPROVAL_GATE_SEQUENCES,
                search_approval_status__isnull=True,
                then=Value("editing"),
            ),
            When(
                current_stage__in=APPROVAL_GATE_SEQUENCES,
                then=F("search_approval_status"),
            ),
            default=Value("not_required"),
            output_field=CharField(),
        )
    )


def _with_effective_approval_data(queryset):
    approval_queryset = Approval.objects.select_related(
        "requested_by",
        "decided_by",
        "staled_by",
        "financial_scenario",
        "ai_analysis",
    ).order_by("-attempt", "-requested_at")
    stage_queryset = (
        StageRecord.objects.filter(
            sequence__in={2, 5},
            is_legacy=False,
        )
        .prefetch_related(
            Prefetch(
                "approvals",
                queryset=approval_queryset,
                to_attr="approval_history",
            )
        )
    )
    return queryset.select_related(
        "parcel",
        "selected_ai_analysis",
        "selected_financial_scenario",
    ).prefetch_related(
        Prefetch(
            "stages",
            queryset=stage_queryset,
            to_attr="search_effective_stage_records",
        )
    )


def _ineffective_approved_opportunity_ids(queryset):
    candidates = _with_effective_approval_data(
        queryset.filter(
            current_stage__in={2, 5},
            search_approval_state=Approval.Status.APPROVED,
        )
    )
    return [
        opportunity.pk
        for opportunity in candidates
        if effective_opportunity_search_approval_state(opportunity)
        != Approval.Status.APPROVED
    ]


def _apply_ordering(queryset, raw_ordering):
    ordering = (raw_ordering or "-updated_at").strip()
    descending = ordering.startswith("-")
    field = ordering[1:] if descending else ordering
    if field not in ORDERING_FIELDS:
        allowed = ", ".join(sorted(ORDERING_FIELDS))
        raise serializers.ValidationError(
            {
                "ordering": (
                    f"Unsupported ordering field. Choose one of: {allowed}."
                )
            }
        )

    if field == "name":
        expression = Lower("name")
        expression = expression.desc() if descending else expression.asc()
    else:
        source = (
            "parcel__asking_price"
            if field == "asking_price"
            else field
        )
        expression = F(source)
        expression = (
            expression.desc(nulls_last=True)
            if descending
            else expression.asc(nulls_last=True)
        )
    return queryset.order_by(expression, F("id").asc())


def opportunity_search_queryset(*, organization, actor, params):
    queryset = Opportunity.objects.filter(organization=organization)

    archive_state = _choice(
        params,
        "archive_state",
        ARCHIVE_STATES,
    ) or "active"
    if archive_state == "active":
        queryset = queryset.exclude(status=Opportunity.Status.ARCHIVED)
    elif archive_state == "archived":
        queryset = queryset.filter(status=Opportunity.Status.ARCHIVED)

    query = params.get("q", "").strip()
    if len(query) > 200:
        raise serializers.ValidationError(
            {"q": "Search cannot exceed 200 characters."}
        )
    if query:
        assigned_match = OpportunityAssignment.objects.filter(
            organization=organization,
            opportunity_id=OuterRef("pk"),
            opportunity__organization=organization,
            membership__organization=organization,
            membership__user__is_active=True,
        ).annotate(
            member_full_name=Concat(
                "membership__user__first_name",
                Value(" "),
                "membership__user__last_name",
            )
        ).filter(
            Q(membership__user__email__icontains=query)
            | Q(membership__user__first_name__icontains=query)
            | Q(membership__user__last_name__icontains=query)
            | Q(member_full_name__icontains=query)
        )
        queryset = queryset.annotate(
            search_assigned_member_match=Exists(assigned_match)
        ).filter(
            Q(name__icontains=query)
            | Q(code__icontains=query)
            | Q(parcel__name__icontains=query)
            | Q(parcel__address_line1__icontains=query)
            | Q(parcel__address_line2__icontains=query)
            | Q(parcel__parcel_number__icontains=query)
            | Q(parcel__city__icontains=query)
            | Q(parcel__county__icontains=query)
            | Q(search_assigned_member_match=True)
        )

    stage = params.get("stage", "").strip()
    if stage:
        try:
            stage_value = int(stage)
        except (TypeError, ValueError):
            stage_value = 0
        if stage_value < 1 or stage_value > 9:
            raise serializers.ValidationError(
                {"stage": "Choose a workflow stage from 1 through 9."}
            )
        queryset = queryset.filter(current_stage=stage_value)

    status = _choice(
        params,
        "status",
        set(Opportunity.Status.values),
    )
    if status:
        queryset = queryset.filter(status=status)

    strategy = _choice(
        params,
        "strategy",
        set(FinancialScenario.Strategy.values),
    )
    if strategy:
        queryset = queryset.filter(
            selected_financial_scenario__strategy=strategy,
            selected_financial_scenario__organization=organization,
            selected_financial_scenario__opportunity_id=F("pk"),
        )

    state = params.get("state", "").strip().upper()
    if state:
        if state not in US_STATE_CODES:
            raise serializers.ValidationError(
                {"state": "Choose a valid United States state."}
            )
        queryset = queryset.filter(parcel__state=state)

    county = params.get("county", "").strip()
    if len(county) > 100:
        raise serializers.ValidationError(
            {"county": "County or jurisdiction cannot exceed 100 characters."}
        )
    if county:
        queryset = queryset.filter(parcel__county__iexact=county)

    owner = _membership_filter(
        params=params,
        key="owner",
        organization=organization,
        actor=actor,
    )
    if owner:
        queryset = queryset.filter(owner=owner)

    assigned = _membership_filter(
        params=params,
        key="assigned",
        organization=organization,
        actor=actor,
    )
    if assigned:
        assignment = OpportunityAssignment.objects.filter(
            organization=organization,
            opportunity_id=OuterRef("pk"),
            opportunity__organization=organization,
            membership=assigned,
            membership__organization=organization,
        )
        queryset = queryset.annotate(
            search_assigned_filter_match=Exists(assignment)
        ).filter(search_assigned_filter_match=True)

    queryset = _approval_annotations(queryset, organization)
    approval_state = _choice(
        params,
        "approval_state",
        APPROVAL_STATES,
    )

    created_from = _date(params, "created_from")
    created_to = _date(params, "created_to")
    if created_from and created_to and created_from > created_to:
        raise serializers.ValidationError(
            {"created_to": "Created-to date must be on or after created-from."}
        )
    if created_from:
        queryset = queryset.filter(
            created_at__gte=_workspace_day_start_utc(
                created_from,
                organization,
                field="created_from",
            )
        )
    if created_to:
        if created_to < date.max:
            queryset = queryset.filter(
                created_at__lt=_workspace_day_start_utc(
                    created_to + timedelta(days=1),
                    organization,
                    field="created_to",
                )
            )

    target_from = _date(params, "target_from")
    target_to = _date(params, "target_to")
    if target_from and target_to and target_from > target_to:
        raise serializers.ValidationError(
            {"target_to": "Target-to date must be on or after target-from."}
        )
    if target_from:
        queryset = queryset.filter(target_date__gte=target_from)
    if target_to:
        queryset = queryset.filter(target_date__lte=target_to)

    if approval_state:
        if approval_state in {"approved", "editing"}:
            ineffective_ids = _ineffective_approved_opportunity_ids(
                queryset
            )
            if approval_state == "approved":
                queryset = queryset.filter(
                    search_approval_state=approval_state,
                ).exclude(pk__in=ineffective_ids)
            else:
                queryset = queryset.filter(
                    Q(search_approval_state=approval_state)
                    | Q(pk__in=ineffective_ids)
                )
        else:
            queryset = queryset.filter(
                search_approval_state=approval_state
            )

    workspace_assignments = Membership.objects.filter(
        organization=organization,
    ).select_related("user")
    return _apply_ordering(
        _with_effective_approval_data(queryset)
        .select_related(
            "parcel",
            "created_by",
            "owner__user",
            "selected_financial_scenario",
        )
        .prefetch_related(
            Prefetch(
                "assigned_members",
                queryset=workspace_assignments,
                to_attr="workspace_assigned_members",
            ),
        ),
        params.get("ordering"),
    )
