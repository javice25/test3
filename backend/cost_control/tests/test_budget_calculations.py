from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from core.tests.helpers import verified_user, workspace_for
from cost_control.services.calculations import (
    build_budget_summary,
    calculate_budget_line,
)

from .helpers import (
    create_budget_line,
    create_cost_code,
    create_foundation_graph,
    create_phase,
    create_project_budget,
    create_project_cost_code,
)


METRIC_KEYS = {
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
    "percent_paid",
}


class LivingBudgetCalculationTests(TestCase):
    def setUp(self):
        owner = verified_user("budget-calculations@example.com")
        self.organization = workspace_for(
            owner,
            "Budget Calculation Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="BUDGET-CALC",
        )
        self.budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )

    def line(self, original, *, forecast=None, assignment=None, **overrides):
        return create_budget_line(
            self.organization,
            self.budget,
            assignment or self.graph["assignment"],
            original_amount=original,
            forecast_to_complete=forecast,
            **overrides,
        )

    def test_phase_2a_line_calculation_uses_decimal_and_zero_providers(self):
        line = self.line("1000.00")
        result = calculate_budget_line(line)

        self.assertTrue(METRIC_KEYS.issubset(result))
        for key in METRIC_KEYS:
            with self.subTest(metric=key):
                self.assertIsInstance(result[key], Decimal)
        self.assertEqual(result["original_budget"], Decimal("1000.00"))
        self.assertEqual(result["approved_changes"], Decimal("0.00"))
        self.assertEqual(result["revised_budget"], Decimal("1000.00"))
        self.assertEqual(result["committed"], Decimal("0.00"))
        self.assertEqual(result["incurred"], Decimal("0.00"))
        self.assertEqual(result["paid"], Decimal("0.00"))
        self.assertEqual(result["retainage_held"], Decimal("0.00"))
        self.assertEqual(
            result["effective_forecast_to_complete"],
            Decimal("1000.00"),
        )
        self.assertEqual(
            result["projected_final_cost"],
            Decimal("1000.00"),
        )
        self.assertEqual(result["variance_to_budget"], Decimal("0.00"))
        self.assertEqual(
            result["uncommitted_balance"],
            Decimal("1000.00"),
        )
        self.assertEqual(
            result["unpaid_budget_balance"],
            Decimal("1000.00"),
        )
        self.assertEqual(result["percent_paid"], Decimal("0.00"))

    def test_explicit_forecast_overrides_fallback_and_positive_variance(self):
        result = calculate_budget_line(
            self.line("1000.00", forecast="825.25")
        )

        self.assertEqual(
            result["effective_forecast_to_complete"],
            Decimal("825.25"),
        )
        self.assertEqual(
            result["projected_final_cost"],
            Decimal("825.25"),
        )
        self.assertEqual(
            result["variance_to_budget"],
            Decimal("174.75"),
        )

    def test_negative_variance_means_projected_over_budget(self):
        result = calculate_budget_line(
            self.line("1000.00", forecast="1100.00")
        )

        self.assertEqual(
            result["variance_to_budget"],
            Decimal("-100.00"),
        )

    def test_zero_revised_budget_has_zero_percent_paid(self):
        result = calculate_budget_line(self.line("0.00"))

        self.assertEqual(result["revised_budget"], Decimal("0.00"))
        self.assertEqual(result["percent_paid"], Decimal("0.00"))
        self.assertEqual(
            result["effective_forecast_to_complete"],
            Decimal("0.00"),
        )

    def test_external_financial_providers_are_separate_and_decimal_based(self):
        line = self.line("1000.00", forecast=None)
        providers = {
            "approved_changes": lambda selected: Decimal("100.00"),
            "committed": Decimal("700.00"),
            "incurred": lambda selected: Decimal("400.00"),
            "paid": Decimal("275.00"),
            "retainage_held": Decimal("25.00"),
        }

        result = calculate_budget_line(line, providers=providers)

        self.assertEqual(result["revised_budget"], Decimal("1100.00"))
        self.assertEqual(
            result["effective_forecast_to_complete"],
            Decimal("700.00"),
        )
        self.assertEqual(
            result["projected_final_cost"],
            Decimal("1100.00"),
        )
        self.assertEqual(result["variance_to_budget"], Decimal("0.00"))
        self.assertEqual(
            result["uncommitted_balance"],
            Decimal("400.00"),
        )
        self.assertEqual(
            result["unpaid_budget_balance"],
            Decimal("825.00"),
        )
        self.assertEqual(result["percent_paid"], Decimal("25.00"))
        self.assertEqual(result["retainage_held"], Decimal("25.00"))

    def test_calculation_providers_reject_boolean_values(self):
        line = self.line("100.00")

        with self.assertRaises(ValidationError):
            calculate_budget_line(line, providers={"paid": True})

    def test_summary_rolls_up_phases_hierarchical_divisions_and_project(self):
        root = self.graph["cost_code"]
        first_child = create_cost_code(
            self.organization,
            code="BUDGET-CALC-CHILD-A",
            parent=root,
            sort_order=20,
        )
        second_child = create_cost_code(
            self.organization,
            code="BUDGET-CALC-CHILD-B",
            parent=root,
            sort_order=30,
        )
        flat = create_cost_code(
            self.organization,
            code="BUDGET-CALC-FLAT",
            sort_order=40,
        )
        second_phase = create_phase(
            self.organization,
            self.graph["project"],
            code="BUDGET-CALC-PHASE-B",
            sort_order=20,
        )
        child_a_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            first_child,
            sort_order=20,
        )
        child_b_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            second_phase,
            second_child,
            sort_order=30,
        )
        flat_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            second_phase,
            flat,
            sort_order=40,
        )

        self.line("100.10", sort_order=10)
        self.line("200.20", assignment=child_a_assignment, sort_order=20)
        self.line("300.30", assignment=child_b_assignment, sort_order=30)
        self.line("400.40", assignment=flat_assignment, sort_order=40)
        excluded = self.line(
            "999.99",
            assignment=create_project_cost_code(
                self.organization,
                self.graph["project"],
                self.graph["phase"],
                create_cost_code(
                    self.organization,
                    code="BUDGET-CALC-INACTIVE",
                    sort_order=50,
                ),
                sort_order=50,
            ),
            sort_order=50,
            is_active=False,
        )

        summary = build_budget_summary(self.budget)

        self.assertEqual(str(summary["budget_id"]), str(self.budget.pk))
        self.assertEqual(
            str(summary["project_id"]),
            str(self.graph["project"].pk),
        )
        self.assertEqual(summary["currency"], "USD")
        self.assertEqual(len(summary["lines"]), 4)
        self.assertNotIn(
            str(excluded.pk),
            {str(item["budget_line_id"]) for item in summary["lines"]},
        )

        phases = {
            str(item["phase_id"]): item for item in summary["phases"]
        }
        self.assertEqual(
            phases[str(self.graph["phase"].pk)]["original_budget"],
            Decimal("300.30"),
        )
        self.assertEqual(
            phases[str(second_phase.pk)]["original_budget"],
            Decimal("700.70"),
        )

        divisions = {
            str(item["cost_code_id"]): item
            for item in summary["divisions"]
        }
        self.assertEqual(
            divisions[str(root.pk)]["original_budget"],
            Decimal("600.60"),
        )
        self.assertEqual(
            divisions[str(flat.pk)]["original_budget"],
            Decimal("400.40"),
        )
        self.assertEqual(
            summary["totals"]["original_budget"],
            Decimal("1001.00"),
        )
        self.assertEqual(
            summary["totals"]["revised_budget"],
            Decimal("1001.00"),
        )
        self.assertEqual(
            summary["totals"]["projected_final_cost"],
            Decimal("1001.00"),
        )
        for collection in (
            summary["lines"],
            summary["phases"],
            summary["divisions"],
            [summary["totals"]],
        ):
            for record in collection:
                for key in METRIC_KEYS:
                    with self.subTest(record=record, metric=key):
                        self.assertIsInstance(record[key], Decimal)

    def test_flat_catalog_codes_each_roll_up_as_their_own_division(self):
        flat_b = create_cost_code(
            self.organization,
            code="BUDGET-CALC-FLAT-B",
            sort_order=20,
        )
        assignment_b = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            flat_b,
            sort_order=20,
        )
        self.line("10.00")
        self.line("20.00", assignment=assignment_b, sort_order=20)

        summary = build_budget_summary(self.budget)

        self.assertEqual(len(summary["divisions"]), 2)
        self.assertEqual(
            {
                str(item["cost_code_id"])
                for item in summary["divisions"]
            },
            {str(self.graph["cost_code"].pk), str(flat_b.pk)},
        )

    def test_decimal_totals_do_not_accumulate_binary_float_error(self):
        second_code = create_cost_code(
            self.organization,
            code="BUDGET-CALC-EXACT",
            sort_order=20,
        )
        second_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            second_code,
            sort_order=20,
        )
        self.line("0.10")
        self.line("0.20", assignment=second_assignment, sort_order=20)

        total = build_budget_summary(self.budget)["totals"][
            "original_budget"
        ]
        self.assertEqual(total, Decimal("0.30"))
        self.assertNotIsInstance(total, float)
