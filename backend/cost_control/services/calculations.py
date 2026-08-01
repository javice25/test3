from collections import defaultdict
from decimal import Decimal, InvalidOperation, localcontext

from django.core.exceptions import ValidationError

from cost_control.models import BudgetLine, CostCode


ZERO_MONEY = Decimal("0.00")
MONEY_QUANTUM = Decimal("0.01")
PERCENT_QUANTUM = Decimal("0.01")

MONEY_METRICS = (
    "original_budget",
    "approved_changes",
    "revised_budget",
    "committed",
    "incurred",
    "paid",
    "retainage_held",
    "effective_forecast_to_complete",
    "projected_final_cost",
    "variance_to_budget",
    "uncommitted_balance",
    "unpaid_budget_balance",
)
ALL_METRICS = (*MONEY_METRICS, "percent_paid")
PROVIDER_NAMES = (
    "approved_changes",
    "committed",
    "incurred",
    "paid",
    "retainage_held",
)


class Phase2ABudgetProviders:
    """Phase 2A adapter points for financial records introduced later."""

    def approved_changes(self, line):
        return ZERO_MONEY

    def committed(self, line):
        return ZERO_MONEY

    def incurred(self, line):
        return ZERO_MONEY

    def paid(self, line):
        return ZERO_MONEY

    def retainage_held(self, line):
        return ZERO_MONEY


DEFAULT_PROVIDERS = Phase2ABudgetProviders()


def _decimal_value(value, *, field_name):
    if isinstance(value, (bool, float)):
        raise ValidationError(
            {
                field_name: (
                    "Budget calculations do not accept boolean or float "
                    "values."
                )
            }
        )
    try:
        result = value if isinstance(value, Decimal) else Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError(
            {field_name: "Budget calculation values must be decimal numbers."}
        ) from exc
    if not result.is_finite():
        raise ValidationError(
            {field_name: "Budget calculation values must be finite."}
        )
    return result


def _money(value, *, field_name):
    return _decimal_value(value, field_name=field_name).quantize(
        MONEY_QUANTUM
    )


def _provider_value(providers, name, line):
    source = providers or DEFAULT_PROVIDERS
    if isinstance(source, dict):
        value = source.get(name, ZERO_MONEY)
    else:
        value = getattr(source, name, ZERO_MONEY)
    if callable(value):
        value = value(line)
    return _money(value, field_name=name)


def _percent_paid(*, paid, revised_budget):
    if revised_budget == ZERO_MONEY:
        return Decimal("0.00")
    with localcontext() as context:
        context.prec = 50
        return ((paid / revised_budget) * Decimal("100")).quantize(
            PERCENT_QUANTUM
        )


def calculate_budget_line(line, *, providers=None):
    """Return one line's living-budget metrics using Decimal arithmetic.

    A positive ``variance_to_budget`` means projected under budget. A
    negative value means projected over budget. Phase 2A's provider methods
    return zero and are intentionally replaceable by later financial domains.
    """

    with localcontext() as context:
        context.prec = 50
        original = _money(
            line.original_amount,
            field_name="original_amount",
        )
        values = {
            name: _provider_value(providers, name, line)
            for name in PROVIDER_NAMES
        }
        revised = _money(
            original + values["approved_changes"],
            field_name="revised_budget",
        )
        if line.forecast_to_complete is None:
            forecast = max(revised - values["incurred"], ZERO_MONEY)
        else:
            forecast = _money(
                line.forecast_to_complete,
                field_name="forecast_to_complete",
            )
        projected = _money(
            values["incurred"] + forecast,
            field_name="projected_final_cost",
        )
        result = {
            "original_budget": original,
            "approved_changes": values["approved_changes"],
            "revised_budget": revised,
            "committed": values["committed"],
            "incurred": values["incurred"],
            "paid": values["paid"],
            "retainage_held": values["retainage_held"],
            "effective_forecast_to_complete": forecast,
            "projected_final_cost": projected,
            "variance_to_budget": _money(
                revised - projected,
                field_name="variance_to_budget",
            ),
            "uncommitted_balance": _money(
                revised - values["committed"],
                field_name="uncommitted_balance",
            ),
            "unpaid_budget_balance": _money(
                revised - values["paid"],
                field_name="unpaid_budget_balance",
            ),
        }
        result["percent_paid"] = _percent_paid(
            paid=result["paid"],
            revised_budget=result["revised_budget"],
        )
        return result


def _aggregate(metric_rows):
    rows = list(metric_rows)
    totals = {name: ZERO_MONEY for name in MONEY_METRICS}
    with localcontext() as context:
        context.prec = 50
        for row in rows:
            for name in MONEY_METRICS:
                totals[name] += row[name]
        for name in MONEY_METRICS:
            totals[name] = totals[name].quantize(MONEY_QUANTUM)
    totals["percent_paid"] = _percent_paid(
        paid=totals["paid"],
        revised_budget=totals["revised_budget"],
    )
    return totals


def _top_level_cost_code(cost_code_id, catalog):
    current_id = cost_code_id
    seen = set()
    while current_id:
        if current_id in seen:
            raise ValidationError(
                {"cost_code": "Cost-code hierarchy contains a cycle."}
            )
        seen.add(current_id)
        current = catalog.get(current_id)
        if current is None or current["parent_id"] is None:
            return current_id
        current_id = current["parent_id"]
    return cost_code_id


def build_budget_summary(budget, *, providers=None):
    """Roll active budget lines up by phase, catalog root, and project."""

    lines = list(
        BudgetLine.objects.for_org(budget.organization_id)
        .filter(
            budget=budget,
            budget__project_id=budget.project_id,
            is_active=True,
            project_cost_code__organization_id=budget.organization_id,
            project_cost_code__project_id=budget.project_id,
            project_cost_code__phase__project_id=budget.project_id,
            project_cost_code__cost_code__organization_id=(
                budget.organization_id
            ),
        )
        .select_related(
            "project_cost_code__phase",
            "project_cost_code__cost_code",
        )
        .order_by(
            "project_cost_code__phase__sort_order",
            "sort_order",
            "project_cost_code__cost_code__code",
            "id",
        )
    )
    catalog = {
        row["id"]: row
        for row in CostCode.objects.for_org(budget.organization_id).values(
            "id",
            "parent_id",
            "code",
            "name",
            "sort_order",
        )
    }

    line_results = []
    phase_rows = defaultdict(list)
    division_rows = defaultdict(list)
    phase_objects = {}
    division_ids = {}

    for line in lines:
        assignment = line.project_cost_code
        cost_code = assignment.cost_code
        phase = assignment.phase
        metrics = calculate_budget_line(line, providers=providers)
        root_id = _top_level_cost_code(cost_code.pk, catalog)
        phase_objects[phase.pk] = phase
        division_ids[root_id] = catalog.get(
            root_id,
            {
                "id": root_id,
                "code": cost_code.code,
                "name": cost_code.name,
                "sort_order": cost_code.sort_order,
            },
        )
        phase_rows[phase.pk].append(metrics)
        division_rows[root_id].append(metrics)
        line_results.append(
            {
                "budget_line_id": line.pk,
                "project_cost_code_id": assignment.pk,
                "phase_id": phase.pk,
                "cost_code_id": cost_code.pk,
                "top_level_cost_code_id": root_id,
                **metrics,
            }
        )

    phases = []
    for phase_id in sorted(
        phase_rows,
        key=lambda value: (
            phase_objects[value].sort_order,
            phase_objects[value].code,
            str(value),
        ),
    ):
        phase = phase_objects[phase_id]
        phases.append(
            {
                "phase_id": phase_id,
                "phase_code": phase.code,
                "phase_name": phase.name,
                **_aggregate(phase_rows[phase_id]),
            }
        )

    divisions = []
    for root_id in sorted(
        division_rows,
        key=lambda value: (
            division_ids[value]["sort_order"],
            division_ids[value]["code"],
            str(value),
        ),
    ):
        division = division_ids[root_id]
        divisions.append(
            {
                "cost_code_id": root_id,
                "cost_code_code": division["code"],
                "cost_code_name": division["name"],
                **_aggregate(division_rows[root_id]),
            }
        )

    return {
        "budget_id": budget.pk,
        "project_id": budget.project_id,
        "currency": budget.currency,
        "lines": line_results,
        "phases": phases,
        "divisions": divisions,
        "totals": _aggregate(
            [
                {name: row[name] for name in ALL_METRICS}
                for row in line_results
            ]
        ),
    }
