import hashlib
import json
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import Max
from django.utils import timezone
from rest_framework import serializers

from .approval_services import (
    approval_material_digest,
    approve_stage,
    direct_approve_stage,
    ensure_approval_material_current,
    latest_requested_approval,
    latest_stage_approval,
    mark_approval_stale,
    reject_stage,
    stale_stage_data_approvals,
    submit_stage_approval,
)
from .exceptions import ApprovalConflict
from .models import (
    Approval,
    FinancialScenario,
    Membership,
    Opportunity,
    StageRecord,
    StageTransition,
)
from .services import record_audit


FINANCIAL_FORMULA_VERSION = "paid-beta-v1"
MONEY_QUANTUM = Decimal("0.01")
RATIO_QUANTUM = Decimal("0.0001")
ONE_HUNDRED = Decimal("100")
TWELVE = Decimal("12")
MAX_UNITS = 100_000
MAX_MONEY = Decimal("10000000000")
MAX_PERCENTAGE = Decimal("100")
MAX_INTEREST_RATE = Decimal("50")
MAX_CAP_RATE = Decimal("50")
MAX_AMORTIZATION_MONTHS = 600

COMMON_INPUT_FIELDS = (
    "land_cost",
    "number_of_units",
    "hard_cost_per_unit",
    "infrastructure_cost",
    "soft_cost_percentage",
    "other_project_costs",
)
RENT_INPUT_FIELDS = (
    "monthly_rent_per_unit",
    "vacancy_rate",
    "operating_expense_percentage",
    "cap_rate",
    "loan_amount",
    "interest_rate",
    "amortization_months",
)
SELL_INPUT_FIELDS = (
    "sale_price_per_unit",
    "selling_cost_percentage",
)
INPUT_FIELDS = COMMON_INPUT_FIELDS + RENT_INPUT_FIELDS + SELL_INPUT_FIELDS
OUTPUT_FIELDS = (
    "total_project_cost",
    "gross_annual_rent",
    "effective_gross_income",
    "noi",
    "stabilized_value",
    "annual_debt_service",
    "dscr",
    "projected_profit",
    "margin",
    "return_on_cost",
    "ltv",
    "ltc",
    "gross_sell_out",
    "net_sell_out",
)


def _money(value):
    quantized = value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    return MONEY_QUANTUM * 0 if quantized == 0 else quantized


def _ratio(value):
    if value is None:
        return None
    quantized = value.quantize(RATIO_QUANTUM, rounding=ROUND_HALF_UP)
    return RATIO_QUANTUM * 0 if quantized == 0 else quantized


def _safe_divide(numerator, denominator):
    if denominator == 0:
        return None
    return numerator / denominator


def _canonical_decimal(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    return value


def calculation_hash(strategy, inputs, outputs):
    document = {
        "formula_version": FINANCIAL_FORMULA_VERSION,
        "strategy": strategy,
        "inputs": {
            field: _canonical_decimal(inputs.get(field))
            for field in INPUT_FIELDS
        },
        "outputs": {
            field: _canonical_decimal(outputs.get(field))
            for field in OUTPUT_FIELDS
        },
    }
    canonical = json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def calculate_financial_scenario(strategy, inputs):
    try:
        with localcontext() as context:
            context.prec = 50
            units = Decimal(inputs["number_of_units"])
            hard_cost = units * inputs["hard_cost_per_unit"]
            soft_cost = (
                hard_cost
                * inputs["soft_cost_percentage"]
                / ONE_HUNDRED
            )
            total_project_cost = (
                inputs["land_cost"]
                + hard_cost
                + inputs["infrastructure_cost"]
                + soft_cost
                + inputs["other_project_costs"]
            )

            outputs = {field: None for field in OUTPUT_FIELDS}
            outputs["total_project_cost"] = _money(total_project_cost)

            if strategy == FinancialScenario.Strategy.RENT:
                gross_annual_rent = (
                    inputs["monthly_rent_per_unit"] * units * TWELVE
                )
                effective_gross_income = gross_annual_rent * (
                    Decimal("1")
                    - inputs["vacancy_rate"] / ONE_HUNDRED
                )
                noi = effective_gross_income * (
                    Decimal("1")
                    - inputs["operating_expense_percentage"] / ONE_HUNDRED
                )
                stabilized_value = noi / (
                    inputs["cap_rate"] / ONE_HUNDRED
                )
                loan_amount = inputs["loan_amount"]
                if loan_amount == 0:
                    annual_debt_service = Decimal("0")
                elif inputs["interest_rate"] == 0:
                    annual_debt_service = (
                        loan_amount / Decimal(inputs["amortization_months"])
                    ) * TWELVE
                else:
                    monthly_rate = (
                        inputs["interest_rate"] / ONE_HUNDRED / TWELVE
                    )
                    factor = (
                        Decimal("1") + monthly_rate
                    ) ** inputs["amortization_months"]
                    monthly_payment = (
                        loan_amount
                        * monthly_rate
                        * factor
                        / (factor - Decimal("1"))
                    )
                    annual_debt_service = monthly_payment * TWELVE

                projected_profit = stabilized_value - total_project_cost
                outputs.update(
                    {
                        "gross_annual_rent": _money(gross_annual_rent),
                        "effective_gross_income": _money(
                            effective_gross_income
                        ),
                        "noi": _money(noi),
                        "stabilized_value": _money(stabilized_value),
                        "annual_debt_service": _money(annual_debt_service),
                        "dscr": _ratio(
                            _safe_divide(noi, annual_debt_service)
                        ),
                        "projected_profit": _money(projected_profit),
                        "margin": _ratio(
                            (
                                _safe_divide(
                                    projected_profit,
                                    stabilized_value,
                                )
                                * ONE_HUNDRED
                            )
                            if stabilized_value != 0
                            else None
                        ),
                        "return_on_cost": _ratio(
                            (
                                _safe_divide(
                                    projected_profit,
                                    total_project_cost,
                                )
                                * ONE_HUNDRED
                            )
                            if total_project_cost != 0
                            else None
                        ),
                        "ltv": _ratio(
                            (
                                _safe_divide(
                                    loan_amount,
                                    stabilized_value,
                                )
                                * ONE_HUNDRED
                            )
                            if stabilized_value != 0
                            else None
                        ),
                        "ltc": _ratio(
                            (
                                _safe_divide(
                                    loan_amount,
                                    total_project_cost,
                                )
                                * ONE_HUNDRED
                            )
                            if total_project_cost != 0
                            else None
                        ),
                    }
                )
            elif strategy == FinancialScenario.Strategy.SELL:
                gross_sell_out = (
                    inputs["sale_price_per_unit"] * units
                )
                net_sell_out = gross_sell_out * (
                    Decimal("1")
                    - inputs["selling_cost_percentage"] / ONE_HUNDRED
                )
                projected_profit = net_sell_out - total_project_cost
                outputs.update(
                    {
                        "gross_sell_out": _money(gross_sell_out),
                        "net_sell_out": _money(net_sell_out),
                        "projected_profit": _money(projected_profit),
                        "margin": _ratio(
                            (
                                _safe_divide(
                                    projected_profit,
                                    net_sell_out,
                                )
                                * ONE_HUNDRED
                            )
                            if net_sell_out != 0
                            else None
                        ),
                        "return_on_cost": _ratio(
                            (
                                _safe_divide(
                                    projected_profit,
                                    total_project_cost,
                                )
                                * ONE_HUNDRED
                            )
                            if total_project_cost != 0
                            else None
                        ),
                    }
                )
            else:
                raise serializers.ValidationError(
                    {"strategy": "Choose rent or sell."}
                )
    except (InvalidOperation, OverflowError, ZeroDivisionError) as exc:
        raise serializers.ValidationError(
            {
                "financial_scenario": (
                    "The assumptions exceed the supported calculation range."
                )
            }
        ) from exc

    for field, value in outputs.items():
        if value is None:
            continue
        if not value.is_finite():
            raise serializers.ValidationError(
                {field: "The calculated result must be finite."}
            )
        model_field = FinancialScenario._meta.get_field(field)
        try:
            for validator in model_field.validators:
                validator(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {
                    field: (
                        "The assumptions produce a result outside the "
                        "supported range."
                    )
                }
            ) from exc

    return {
        **outputs,
        "formula_version": FINANCIAL_FORMULA_VERSION,
        "calculation_hash": calculation_hash(strategy, inputs, outputs),
    }


def scenario_input_values(source, strategy):
    values = {field: source.get(field) for field in COMMON_INPUT_FIELDS}
    if strategy == FinancialScenario.Strategy.RENT:
        values.update({field: source.get(field) for field in RENT_INPUT_FIELDS})
        values.update({field: None for field in SELL_INPUT_FIELDS})
    else:
        values.update({field: None for field in RENT_INPUT_FIELDS})
        values.update({field: source.get(field) for field in SELL_INPUT_FIELDS})
    return values


def finance_stage_for(opportunity, *, for_update=False):
    queryset = StageRecord.objects
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.get(
        opportunity=opportunity,
        sequence=5,
        is_legacy=False,
    )


def finance_work_is_authorized(opportunity):
    if opportunity.status != Opportunity.Status.ACTIVE:
        return False
    if opportunity.current_stage == 5:
        return True
    organization = opportunity.organization
    return bool(
        opportunity.current_stage in {3, 4}
        and organization.allow_preclosing_finance
        and organization.preclosing_finance_approved_by_id
        and organization.preclosing_finance_approved_at
    )


def ensure_finance_stage_current(opportunity):
    if opportunity.status != Opportunity.Status.ACTIVE:
        raise ApprovalConflict(
            "opportunity_not_active",
            "Financial scenarios can only change on active opportunities.",
        )
    if not finance_work_is_authorized(opportunity):
        raise ApprovalConflict(
            "finance_stage_not_current",
            (
                "Financial scenarios can only change while Capital Stack & "
                "Financing is current, or while an Organization Owner's "
                "pre-closing finance policy authorizes overlapping work."
            ),
        )


def allowed_financial_scenario_actions(scenario, membership):
    if not membership or membership.role == Membership.Role.VIEWER:
        return []
    finance_work_allowed = finance_work_is_authorized(scenario.opportunity)
    if scenario.status == FinancialScenario.Status.APPROVED and (
        finance_work_allowed
        or (
            scenario.opportunity.status == Opportunity.Status.COMPLETED
            and scenario.opportunity.current_stage >= 5
        )
    ):
        if (
            finance_work_allowed
        ):
            return ["duplicate", "revise"]
        if (
            scenario.opportunity.selected_financial_scenario_id
            == scenario.id
        ):
            return ["revise"]
        return []
    if not finance_work_allowed:
        return []

    actions = ["duplicate"]
    if scenario.status in {
        FinancialScenario.Status.DRAFT,
        FinancialScenario.Status.REJECTED,
    }:
        actions.insert(0, "edit")
        if (
            scenario.opportunity.selected_financial_scenario_id
            != scenario.id
        ):
            actions.append("select")
        if scenario.opportunity.selected_financial_scenario_id == scenario.id:
            actions.append(
                "approve"
                if membership.role == Membership.Role.OWNER
                else "submit"
            )
    elif scenario.status == FinancialScenario.Status.SUBMITTED:
        if membership.role == Membership.Role.OWNER:
            actions.extend(["approve", "reject"])
    return actions


def apply_scenario_calculation(scenario, validated_data, *, actor):
    strategy = validated_data.get("strategy", scenario.strategy)
    merged = {
        field: validated_data.get(field, getattr(scenario, field))
        for field in INPUT_FIELDS
    }
    inputs = scenario_input_values(merged, strategy)
    calculated = calculate_financial_scenario(strategy, inputs)

    scenario.strategy = strategy
    for field, value in inputs.items():
        setattr(scenario, field, value)
    for field, value in calculated.items():
        setattr(scenario, field, value)
    for field in ("name",):
        if field in validated_data:
            setattr(scenario, field, validated_data[field])
    scenario.updated_by = actor
    if scenario.status == FinancialScenario.Status.REJECTED:
        scenario.status = FinancialScenario.Status.DRAFT
        scenario.submitted_by = None
        scenario.submitted_at = None
        scenario.decided_by = None
        scenario.decided_at = None
        scenario.decision_comment = ""
    scenario.save()
    return scenario


def duplicate_financial_scenario(scenario, *, actor, name=None):
    ensure_finance_stage_current(scenario.opportunity)
    inputs = {field: getattr(scenario, field) for field in INPUT_FIELDS}
    values = {
        "organization": scenario.organization,
        "opportunity": scenario.opportunity,
        "name": (name or f"{scenario.name} Copy").strip(),
        "strategy": scenario.strategy,
        "lineage_id": uuid.uuid4(),
        "version": 1,
        "created_by": actor,
        "updated_by": actor,
        **inputs,
        **calculate_financial_scenario(scenario.strategy, inputs),
    }
    duplicated = FinancialScenario.objects.create(**values)
    record_audit(
        organization=duplicated.organization,
        actor=actor,
        event_type="financial_scenario.duplicated",
        target=duplicated,
        description=f"Financial scenario duplicated from {scenario.name}.",
        metadata={
            "opportunity_id": str(duplicated.opportunity_id),
            "source_scenario_id": str(scenario.pk),
        },
    )
    return duplicated


def _datetime_value(value):
    return value.isoformat() if value else None


def _reset_completed_finance_workflow(
    opportunity,
    *,
    finance_stage,
    source_scenario,
    revision,
    actor,
):
    stages = list(
        StageRecord.objects.select_for_update()
        .filter(opportunity=opportunity)
        .order_by("sequence")
    )
    stage_by_sequence = {stage.sequence: stage for stage in stages}
    finance_stage = stage_by_sequence[finance_stage.sequence]
    if finance_stage.status != StageRecord.Status.COMPLETED:
        return False

    prior_workflow = {
        "opportunity_status": opportunity.status,
        "current_stage": opportunity.current_stage,
        "selected_financial_scenario_id": (
            str(opportunity.selected_financial_scenario_id)
            if opportunity.selected_financial_scenario_id
            else None
        ),
        "stages": [
            {
                "id": str(stage.pk),
                "sequence": stage.sequence,
                "status": stage.status,
                "reached_at": _datetime_value(stage.reached_at),
                "completed_at": _datetime_value(stage.completed_at),
            }
            for stage in stages
        ],
    }

    for stage in stages:
        if stage.is_legacy or stage.sequence < 6:
            continue
        stage.status = StageRecord.Status.LOCKED
        stage.reached_at = None
        stage.completed_at = None
        stage.save(
            update_fields=[
                "status",
                "reached_at",
                "completed_at",
                "updated_at",
            ]
        )

    finance_stage.status = StageRecord.Status.CURRENT
    finance_stage.completed_at = None
    finance_stage.save(
        update_fields=["status", "completed_at", "updated_at"]
    )

    opportunity.status = Opportunity.Status.ACTIVE
    opportunity.current_stage = 5
    opportunity.selected_financial_scenario = None
    opportunity.save(
        update_fields=[
            "status",
            "current_stage",
            "selected_financial_scenario",
            "updated_at",
        ]
    )

    changed_fields = [
        "financial_scenario.revision",
        "financial_scenario.selection",
        "workflow.current_stage",
        "workflow.downstream_stages",
    ]
    effective_approvals = (
        Approval.objects.select_for_update(of=("self",))
        .filter(
            opportunity=opportunity,
            stage_record__sequence__gte=5,
            stale_at__isnull=True,
            status__in=[
                Approval.Status.REQUESTED,
                Approval.Status.APPROVED,
            ],
        )
        .select_related("stage_record", "financial_scenario")
    )
    staled_approval_ids = []
    for approval in effective_approvals:
        if mark_approval_stale(
            approval,
            actor=actor,
            reason=(
                "An approved financial scenario was revised after "
                "Capital Stack & Financing completion."
            ),
            changed_fields=changed_fields,
            material_digest_after=approval_material_digest(
                opportunity,
                approval.stage_record,
            ),
        ):
            staled_approval_ids.append(str(approval.pk))

    record_audit(
        organization=opportunity.organization,
        actor=actor,
        event_type="opportunity.finance_reset",
        target=opportunity,
        description=(
            "Capital Stack & Financing reopened after an approved scenario was revised."
        ),
        metadata={
            "source_scenario_id": str(source_scenario.pk),
            "revision_scenario_id": str(revision.pk),
            "prior_workflow": prior_workflow,
            "reset_workflow": {
                "opportunity_status": opportunity.status,
                "current_stage": opportunity.current_stage,
                "selected_financial_scenario_id": None,
                "finance_stage_status": finance_stage.status,
                "relocked_stages": [6, 7, 8, 9],
            },
            "staled_approval_ids": staled_approval_ids,
        },
    )
    return True


def revise_financial_scenario(
    scenario,
    *,
    actor,
    finance_stage,
    name=None,
):
    if scenario.status != FinancialScenario.Status.APPROVED:
        raise ApprovalConflict(
            "approved_scenario_required",
            "Only an approved scenario can be revised.",
        )
    opportunity = scenario.opportunity
    finance_is_current = finance_work_is_authorized(opportunity)
    finance_was_completed = (
        finance_stage.status == StageRecord.Status.COMPLETED
        and (
            opportunity.status == Opportunity.Status.COMPLETED
            or (
                opportunity.status == Opportunity.Status.ACTIVE
                and opportunity.current_stage > 5
            )
        )
    )
    if not finance_is_current and not finance_was_completed:
        raise ApprovalConflict(
            "finance_stage_not_revisable",
            "The approved scenario cannot be revised in this workflow state.",
        )
    if finance_was_completed:
        backed_finance_completion = StageTransition.objects.filter(
            opportunity=opportunity,
            from_stage=finance_stage,
            approval__status=Approval.Status.APPROVED,
            approval__financial_scenario=scenario,
        ).exists()
        if (
            opportunity.selected_financial_scenario_id != scenario.id
            or not backed_finance_completion
        ):
            raise ApprovalConflict(
                "finance_scenario_not_effective",
                "Only the approved scenario used to complete Capital Stack & Financing "
                "can reopen the downstream workflow.",
            )
    highest_version = (
        FinancialScenario.objects.filter(
            organization=scenario.organization,
            lineage_id=scenario.lineage_id,
        ).aggregate(value=Max("version"))["value"]
        or 0
    )
    inputs = {field: getattr(scenario, field) for field in INPUT_FIELDS}
    values = {
        "organization": scenario.organization,
        "opportunity": scenario.opportunity,
        "name": (name or scenario.name).strip(),
        "strategy": scenario.strategy,
        "lineage_id": scenario.lineage_id,
        "version": highest_version + 1,
        "revised_from": scenario,
        "created_by": actor,
        "updated_by": actor,
        **inputs,
        **calculate_financial_scenario(scenario.strategy, inputs),
    }
    try:
        revision = FinancialScenario.objects.create(**values)
    except IntegrityError as exc:
        raise ApprovalConflict(
            "scenario_revision_conflict",
            "Another revision was created. Refresh and try again.",
        ) from exc
    if finance_was_completed:
        _reset_completed_finance_workflow(
            opportunity,
            finance_stage=finance_stage,
            source_scenario=scenario,
            revision=revision,
            actor=actor,
        )
    record_audit(
        organization=revision.organization,
        actor=actor,
        event_type="financial_scenario.revised",
        target=revision,
        description=f"Version {revision.version} created from an approved scenario.",
        metadata={
            "opportunity_id": str(revision.opportunity_id),
            "source_scenario_id": str(scenario.pk),
            "lineage_id": str(revision.lineage_id),
            "version": revision.version,
        },
    )
    return revision


def select_financial_scenario(scenario, *, opportunity, stage_record, actor):
    ensure_finance_stage_current(opportunity)
    if scenario.opportunity_id != opportunity.id:
        raise ApprovalConflict(
            "scenario_opportunity_mismatch",
            "The scenario does not belong to this opportunity.",
        )
    if scenario.status not in {
        FinancialScenario.Status.DRAFT,
        FinancialScenario.Status.REJECTED,
    }:
        raise ApprovalConflict(
            "scenario_not_selectable",
            "Only a draft or rejected scenario can be selected.",
        )
    selected = opportunity.selected_financial_scenario
    if selected and selected.status == FinancialScenario.Status.SUBMITTED:
        raise ApprovalConflict(
            "approval_requested",
            "Decide the pending scenario before selecting another one.",
        )
    prior_id = opportunity.selected_financial_scenario_id
    if prior_id == scenario.id:
        return scenario
    opportunity.selected_financial_scenario = scenario
    opportunity.save(
        update_fields=["selected_financial_scenario", "updated_at"]
    )
    stale_stage_data_approvals(
        stage_record,
        actor=actor,
        changed_fields=["financial_scenario.selection"],
    )
    record_audit(
        organization=opportunity.organization,
        actor=actor,
        event_type="financial_scenario.selected",
        target=scenario,
        description=f"{scenario.name} selected for Capital Stack & Financing.",
        metadata={
            "opportunity_id": str(opportunity.pk),
            "previous_scenario_id": str(prior_id) if prior_id else None,
            "scenario_id": str(scenario.pk),
            "calculation_hash": scenario.calculation_hash,
        },
    )
    return scenario


def submit_financial_scenario(scenario, *, opportunity, stage_record, actor):
    if scenario.status not in {
        FinancialScenario.Status.DRAFT,
        FinancialScenario.Status.REJECTED,
    }:
        raise ApprovalConflict(
            "scenario_not_editable",
            "Only a draft or rejected scenario can be submitted.",
        )
    if opportunity.selected_financial_scenario_id != scenario.id:
        raise ApprovalConflict(
            "scenario_not_selected",
            "Select this scenario before submitting it.",
        )
    ensure_finance_stage_current(opportunity)
    approval = submit_stage_approval(
        opportunity,
        stage_record,
        actor=actor,
        financial_scenario=scenario,
    )
    scenario.status = FinancialScenario.Status.SUBMITTED
    scenario.submitted_by = actor
    scenario.submitted_at = timezone.now()
    scenario.decided_by = None
    scenario.decided_at = None
    scenario.decision_comment = ""
    scenario.updated_by = actor
    scenario.save(
        update_fields=[
            "status",
            "submitted_by",
            "submitted_at",
            "decided_by",
            "decided_at",
            "decision_comment",
            "updated_by",
            "updated_at",
        ]
    )
    record_audit(
        organization=scenario.organization,
        actor=actor,
        event_type="financial_scenario.submitted",
        target=scenario,
        description=f"{scenario.name} submitted for owner approval.",
        metadata={
            "opportunity_id": str(opportunity.pk),
            "approval_id": str(approval.pk),
            "calculation_hash": scenario.calculation_hash,
        },
    )
    return scenario


def _requested_scenario_approval(
    scenario,
    *,
    opportunity,
    stage_record,
    actor,
):
    if scenario.status != FinancialScenario.Status.SUBMITTED:
        raise ApprovalConflict(
            "scenario_not_submitted",
            "This scenario is not awaiting approval.",
        )
    if opportunity.selected_financial_scenario_id != scenario.id:
        raise ApprovalConflict(
            "scenario_not_selected",
            "Only the selected scenario can be decided.",
        )
    approval = latest_requested_approval(opportunity, stage_record)
    if approval.financial_scenario_id != scenario.id:
        raise ApprovalConflict(
            "approval_scenario_mismatch",
            "The pending approval belongs to a different scenario.",
        )
    if not ensure_approval_material_current(approval, actor=actor):
        raise ApprovalConflict(
            "approval_stale",
            "The financial scenario changed. Submit it again.",
        )
    return approval


def approve_financial_scenario(
    scenario,
    *,
    opportunity,
    stage_record,
    actor,
    comment,
    confirm_self_approval,
):
    direct_owner_decision = scenario.status in {
        FinancialScenario.Status.DRAFT,
        FinancialScenario.Status.REJECTED,
    }
    if direct_owner_decision:
        ensure_finance_stage_current(opportunity)
        if opportunity.selected_financial_scenario_id != scenario.id:
            raise ApprovalConflict(
                "scenario_not_selected",
                "Select this scenario before approving it.",
            )
        approval = direct_approve_stage(
            opportunity,
            stage_record,
            actor=actor,
            comment=comment,
            confirm_self_approval=confirm_self_approval,
            financial_scenario=scenario,
        )
        scenario.status = FinancialScenario.Status.SUBMITTED
        scenario.submitted_by = actor
        scenario.submitted_at = timezone.now()
        scenario.decided_by = None
        scenario.decided_at = None
        scenario.decision_comment = ""
        scenario.updated_by = actor
        scenario.save(
            update_fields=[
                "status",
                "submitted_by",
                "submitted_at",
                "decided_by",
                "decided_at",
                "decision_comment",
                "updated_by",
                "updated_at",
            ]
        )
    else:
        approval = _requested_scenario_approval(
            scenario,
            opportunity=opportunity,
            stage_record=stage_record,
            actor=actor,
        )
        approve_stage(
            approval,
            actor=actor,
            comment=comment,
            confirm_self_approval=confirm_self_approval,
        )
    scenario.status = FinancialScenario.Status.APPROVED
    scenario.decided_by = actor
    scenario.decided_at = timezone.now()
    scenario.decision_comment = comment.strip()
    scenario.updated_by = actor
    scenario.save(
        update_fields=[
            "status",
            "decided_by",
            "decided_at",
            "decision_comment",
            "updated_by",
            "updated_at",
        ]
    )
    record_audit(
        organization=scenario.organization,
        actor=actor,
        event_type="financial_scenario.approved",
        target=scenario,
        description=(
            f"{scenario.name} approved for Capital Stack & Financing."
        ),
        metadata={
            "opportunity_id": str(opportunity.pk),
            "approval_id": str(approval.pk),
            "calculation_hash": scenario.calculation_hash,
            "direct_owner_decision": direct_owner_decision,
        },
    )
    return scenario


def reject_financial_scenario(
    scenario,
    *,
    opportunity,
    stage_record,
    actor,
    comment,
):
    approval = _requested_scenario_approval(
        scenario,
        opportunity=opportunity,
        stage_record=stage_record,
        actor=actor,
    )
    reject_stage(approval, actor=actor, comment=comment)
    scenario.status = FinancialScenario.Status.REJECTED
    scenario.decided_by = actor
    scenario.decided_at = timezone.now()
    scenario.decision_comment = comment.strip()
    scenario.updated_by = actor
    scenario.save(
        update_fields=[
            "status",
            "decided_by",
            "decided_at",
            "decision_comment",
            "updated_by",
            "updated_at",
        ]
    )
    record_audit(
        organization=scenario.organization,
        actor=actor,
        event_type="financial_scenario.rejected",
        target=scenario,
        description=f"{scenario.name} rejected for revision.",
        metadata={
            "opportunity_id": str(opportunity.pk),
            "approval_id": str(approval.pk),
        },
    )
    return scenario


def effective_finance_approval(opportunity, stage_record, *, actor):
    scenario = opportunity.selected_financial_scenario
    if not scenario:
        raise ApprovalConflict(
            "approval_required",
            "Select, submit, and approve a financial scenario first.",
        )
    if (
        scenario.organization_id != opportunity.organization_id
        or scenario.opportunity_id != opportunity.id
    ):
        raise ApprovalConflict(
            "financial_scenario_mismatch",
            "The selected financial scenario does not belong to this opportunity.",
        )
    if scenario.status != FinancialScenario.Status.APPROVED:
        raise ApprovalConflict(
            "approval_required",
            "The selected financial scenario requires owner approval.",
        )
    approval = latest_stage_approval(stage_record, for_update=True)
    if not approval or approval.financial_scenario_id != scenario.id:
        raise ApprovalConflict(
            "approval_required",
            "The selected financial scenario requires owner approval.",
        )
    if approval.status != "approved" or approval.stale_at:
        raise ApprovalConflict(
            "approval_required",
            "The selected financial scenario requires a current approval.",
        )
    if not ensure_approval_material_current(approval, actor=actor):
        raise ApprovalConflict(
            "approval_stale",
            "The selected financial scenario approval is stale.",
        )
    return approval


def finance_stage_has_effective_scenario_approval(stage_record):
    opportunity = stage_record.opportunity
    scenario = opportunity.selected_financial_scenario
    if not scenario:
        return False
    if (
        scenario.organization_id != opportunity.organization_id
        or scenario.opportunity_id != opportunity.id
        or scenario.status != FinancialScenario.Status.APPROVED
    ):
        return False
    approval = latest_stage_approval(stage_record)
    if (
        not approval
        or approval.status != "approved"
        or approval.stale_at
        or approval.financial_scenario_id != scenario.id
    ):
        return False
    return approval.material_digest == approval_material_digest(
        opportunity,
        stage_record,
    )
