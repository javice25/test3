from decimal import Decimal

from django.test import TestCase

from core.tests.helpers import verified_user, workspace_for
from cost_control.models import ProjectCommitment
from cost_control.services.calculations import (
    build_budget_summary,
    calculate_budget_line,
)
from cost_control.services.commitments import (
    add_commitment_line,
    create_draft_commitment,
    deactivate_commitment_line,
    execute_commitment,
    void_commitment,
)
from cost_control.services.vendors import create_vendor

from .helpers import (
    create_budget_line,
    create_cost_code,
    create_foundation_graph,
    create_phase,
    create_project_budget,
    create_project_cost_code,
)


class CommitmentBudgetRollupTests(TestCase):
    def setUp(self):
        self.owner = verified_user("commitment-rollups@example.com")
        self.organization = workspace_for(
            self.owner,
            "Commitment Rollup Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="COMMIT-ROLLUP",
        )
        self.budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        self.budget_line = create_budget_line(
            self.organization,
            self.budget,
            self.graph["assignment"],
            original_amount="1000.00",
        )
        self.vendor = create_vendor(
            organization=self.organization,
            actor=self.owner,
            vendor_code="ROLLUP-VENDOR",
            legal_name="Rollup Vendor LLC",
            vendor_type="subcontractor",
        )

    def create_commitment(self, number, *, assignment=None, lines=None):
        commitment = create_draft_commitment(
            organization=self.organization,
            actor=self.owner,
            project=self.graph["project"],
            vendor=self.vendor,
            commitment_number=number,
            title=f"Commitment {number}",
            commitment_type=ProjectCommitment.Type.SUBCONTRACT,
        )
        created_lines = []
        for index, values in enumerate(lines or [], start=1):
            line_assignment = values.get(
                "assignment",
                assignment or self.graph["assignment"],
            )
            created_lines.append(
                add_commitment_line(
                    organization=self.organization,
                    actor=self.owner,
                    commitment=commitment,
                    project_cost_code=line_assignment,
                    line_number=values.get("line_number", index),
                    description=values.get(
                        "description",
                        f"Commitment line {index}",
                    ),
                    quantity=values["quantity"],
                    unit_cost=values["unit_cost"],
                )
            )
        commitment.refresh_from_db()
        return commitment, created_lines

    @staticmethod
    def line_metrics(summary):
        return {
            str(row["project_cost_code_id"]): row
            for row in summary["lines"]
        }

    def test_draft_commitment_does_not_contribute_committed_amount(self):
        commitment, _ = self.create_commitment(
            "SC-DRAFT",
            lines=[{"quantity": "2.0000", "unit_cost": "125.25"}],
        )

        summary = build_budget_summary(self.budget)
        metrics = self.line_metrics(summary)[str(self.graph["assignment"].pk)]

        self.assertEqual(commitment.status, ProjectCommitment.Status.DRAFT)
        self.assertEqual(commitment.current_amount, Decimal("250.50"))
        self.assertEqual(metrics["committed"], Decimal("0.00"))
        self.assertEqual(summary["totals"]["committed"], Decimal("0.00"))
        self.assertEqual(
            summary["totals"]["uncommitted_balance"],
            Decimal("1000.00"),
        )

    def test_execution_rolls_committed_amount_to_cost_code_and_project(self):
        second_code = create_cost_code(
            self.organization,
            code="COMMIT-ROLLUP-COST-2",
            sort_order=20,
        )
        second_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            second_code,
            sort_order=20,
        )
        create_budget_line(
            self.organization,
            self.budget,
            second_assignment,
            original_amount="500.00",
            sort_order=20,
        )
        commitment, _ = self.create_commitment(
            "SC-EXECUTE",
            lines=[
                {"quantity": "2.0000", "unit_cost": "125.25"},
                {
                    "assignment": second_assignment,
                    "quantity": "3.0000",
                    "unit_cost": "50.10",
                },
            ],
        )

        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )
        summary = build_budget_summary(self.budget)
        metrics = self.line_metrics(summary)

        self.assertEqual(
            metrics[str(self.graph["assignment"].pk)]["committed"],
            Decimal("250.50"),
        )
        self.assertEqual(
            calculate_budget_line(self.budget_line)["committed"],
            Decimal("250.50"),
        )
        self.assertEqual(
            metrics[str(second_assignment.pk)]["committed"],
            Decimal("150.30"),
        )
        self.assertEqual(
            summary["totals"]["committed"],
            Decimal("400.80"),
        )
        self.assertEqual(
            summary["totals"]["uncommitted_balance"],
            Decimal("1099.20"),
        )

    def test_multiple_executed_commitments_and_lines_are_summed(self):
        first, _ = self.create_commitment(
            "SC-MULTI-1",
            lines=[
                {"quantity": "1.0000", "unit_cost": "100.10"},
                {"quantity": "2.0000", "unit_cost": "25.05"},
            ],
        )
        second, _ = self.create_commitment(
            "SC-MULTI-2",
            lines=[{"quantity": "4.0000", "unit_cost": "12.50"}],
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=first,
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=second,
        )

        summary = build_budget_summary(self.budget)

        self.assertEqual(
            summary["lines"][0]["committed"],
            Decimal("200.20"),
        )
        self.assertEqual(
            summary["phases"][0]["committed"],
            Decimal("200.20"),
        )
        self.assertEqual(
            summary["divisions"][0]["committed"],
            Decimal("200.20"),
        )
        self.assertEqual(
            summary["totals"]["committed"],
            Decimal("200.20"),
        )

    def test_void_commitments_and_inactive_lines_are_excluded(self):
        kept, kept_lines = self.create_commitment(
            "SC-KEPT",
            lines=[
                {"quantity": "1.0000", "unit_cost": "175.00"},
                {"quantity": "1.0000", "unit_cost": "999.00"},
            ],
        )
        deactivate_commitment_line(
            organization=self.organization,
            actor=self.owner,
            line=kept_lines[1],
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=kept,
        )
        voided, _ = self.create_commitment(
            "SC-VOIDED",
            lines=[{"quantity": "1.0000", "unit_cost": "300.00"}],
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=voided,
        )
        void_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=voided,
            reason="Scope cancelled before mobilization.",
        )

        summary = build_budget_summary(self.budget)

        self.assertEqual(
            summary["totals"]["committed"],
            Decimal("175.00"),
        )
        self.assertEqual(
            summary["totals"]["uncommitted_balance"],
            Decimal("825.00"),
        )

    def test_rollup_is_tenant_and_project_scoped(self):
        own_commitment, _ = self.create_commitment(
            "SC-OWN",
            lines=[{"quantity": "1.0000", "unit_cost": "125.00"}],
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=own_commitment,
        )

        other_owner = verified_user("other-commitment-rollups@example.com")
        other_organization = workspace_for(
            other_owner,
            "Other Commitment Rollup Workspace",
        )
        other_graph = create_foundation_graph(
            other_organization,
            stem="OTHER-COMMIT-ROLLUP",
        )
        other_vendor = create_vendor(
            organization=other_organization,
            actor=other_owner,
            vendor_code="OTHER-VENDOR",
            legal_name="Other Vendor LLC",
            vendor_type="subcontractor",
        )
        other_commitment = create_draft_commitment(
            organization=other_organization,
            actor=other_owner,
            project=other_graph["project"],
            vendor=other_vendor,
            commitment_number="SC-FOREIGN",
            title="Foreign Commitment",
            commitment_type=ProjectCommitment.Type.SUBCONTRACT,
        )
        add_commitment_line(
            organization=other_organization,
            actor=other_owner,
            commitment=other_commitment,
            project_cost_code=other_graph["assignment"],
            line_number=1,
            description="Foreign line",
            quantity="1.0000",
            unit_cost="900.00",
        )
        execute_commitment(
            organization=other_organization,
            actor=other_owner,
            commitment=other_commitment,
        )

        summary = build_budget_summary(self.budget)

        self.assertEqual(
            summary["totals"]["committed"],
            Decimal("125.00"),
        )
        self.assertEqual(
            summary["totals"]["uncommitted_balance"],
            Decimal("875.00"),
        )

    def test_decimal_rounding_is_exact_and_never_uses_binary_float(self):
        commitment, _ = self.create_commitment(
            "SC-PRECISION",
            lines=[
                {"quantity": "1.0000", "unit_cost": "0.10"},
                {"quantity": "1.0000", "unit_cost": "0.20"},
                {"quantity": "3.3333", "unit_cost": "0.03"},
            ],
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )

        summary = build_budget_summary(self.budget)
        committed = summary["totals"]["committed"]

        self.assertEqual(committed, Decimal("0.40"))
        self.assertIsInstance(committed, Decimal)
        self.assertNotIsInstance(committed, float)
        self.assertEqual(
            summary["totals"]["uncommitted_balance"],
            Decimal("999.60"),
        )

    def test_project_total_includes_commitments_without_a_budget_line(self):
        unbudgeted_code = create_cost_code(
            self.organization,
            code="COMMIT-ROLLUP-UNBUDGETED",
            sort_order=30,
        )
        unbudgeted_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            unbudgeted_code,
            sort_order=30,
        )
        commitment, _ = self.create_commitment(
            "SC-UNBUDGETED",
            assignment=unbudgeted_assignment,
            lines=[{"quantity": "1.0000", "unit_cost": "75.25"}],
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )

        with self.assertNumQueries(4):
            summary = build_budget_summary(self.budget)
        metrics = self.line_metrics(summary)[str(unbudgeted_assignment.pk)]

        self.assertIsNone(metrics["budget_line_id"])
        self.assertFalse(metrics["is_budgeted"])
        self.assertEqual(metrics["original_budget"], Decimal("0.00"))
        self.assertEqual(metrics["committed"], Decimal("75.25"))
        self.assertEqual(
            metrics["uncommitted_balance"],
            Decimal("-75.25"),
        )
        self.assertEqual(
            summary["totals"]["committed"],
            Decimal("75.25"),
        )
        self.assertEqual(
            summary["totals"]["uncommitted_balance"],
            Decimal("924.75"),
        )

    def test_summary_query_count_is_constant_with_many_commitment_lines(self):
        first, _ = self.create_commitment(
            "SC-QUERY-1",
            lines=[
                {"quantity": "1.0000", "unit_cost": "10.00"},
                {"quantity": "1.0000", "unit_cost": "20.00"},
                {"quantity": "1.0000", "unit_cost": "30.00"},
            ],
        )
        second, _ = self.create_commitment(
            "SC-QUERY-2",
            lines=[
                {"quantity": "1.0000", "unit_cost": "40.00"},
                {"quantity": "1.0000", "unit_cost": "50.00"},
            ],
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=first,
        )
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=second,
        )

        with self.assertNumQueries(3):
            summary = build_budget_summary(self.budget)

        self.assertEqual(
            summary["totals"]["committed"],
            Decimal("150.00"),
        )
