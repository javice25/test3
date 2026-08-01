from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from core.tests.helpers import verified_user, workspace_for
from cost_control.models import BudgetLine, ProjectBudget
from cost_control.services.calculations import build_budget_summary

from .helpers import (
    create_budget_line,
    create_cost_code,
    create_foundation_graph,
    create_phase,
    create_project,
    create_project_budget,
    create_project_cost_code,
)


class LivingBudgetModelTests(TestCase):
    def setUp(self):
        self.owner = verified_user("budget-model-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Budget Model Workspace",
        )
        self.foreign_owner = verified_user(
            "budget-model-foreign@example.com"
        )
        self.foreign_organization = workspace_for(
            self.foreign_owner,
            "Foreign Budget Model Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="BUDGET-MODEL",
        )
        self.foreign_graph = create_foundation_graph(
            self.foreign_organization,
            stem="FOREIGN-BUDGET-MODEL",
        )

    def assert_model_rejected(self, callback):
        with self.assertRaises((ValidationError, IntegrityError, ValueError)):
            with transaction.atomic():
                callback()

    def test_budget_and_lines_are_explicitly_organization_scoped(self):
        own_budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        own_line = create_budget_line(
            self.organization,
            own_budget,
            self.graph["assignment"],
            original_amount="123.45",
        )
        foreign_budget = create_project_budget(
            self.foreign_organization,
            self.foreign_graph["project"],
        )
        foreign_line = create_budget_line(
            self.foreign_organization,
            foreign_budget,
            self.foreign_graph["assignment"],
        )

        self.assertEqual(
            list(ProjectBudget.objects.for_org(self.organization)),
            [own_budget],
        )
        self.assertEqual(
            list(BudgetLine.objects.for_org(self.organization)),
            [own_line],
        )
        self.assertFalse(
            ProjectBudget.objects.for_org(self.organization)
            .filter(pk=foreign_budget.pk)
            .exists()
        )
        self.assertFalse(
            BudgetLine.objects.for_org(self.organization)
            .filter(pk=foreign_line.pk)
            .exists()
        )

    def test_budget_requires_one_valid_project_tenant_graph(self):
        self.assert_model_rejected(
            lambda: create_project_budget(
                self.organization,
                self.foreign_graph["project"],
            )
        )
        self.assert_model_rejected(
            lambda: create_project_budget(
                self.foreign_organization,
                self.graph["project"],
            )
        )

    def test_budget_name_version_and_currency_are_validated(self):
        for invalid_name in ("", "   "):
            with self.subTest(name=invalid_name):
                self.assert_model_rejected(
                    lambda invalid_name=invalid_name: create_project_budget(
                        self.organization,
                        self.graph["project"],
                        name=invalid_name,
                    )
                )
        for invalid_version in (0, -1):
            with self.subTest(version=invalid_version):
                self.assert_model_rejected(
                    lambda invalid_version=invalid_version: (
                        create_project_budget(
                            self.organization,
                            self.graph["project"],
                            version_number=invalid_version,
                        )
                    )
                )
        self.assert_model_rejected(
            lambda: create_project_budget(
                self.organization,
                self.graph["project"],
                currency="EUR",
            )
        )

    def test_project_and_version_are_unique_but_version_is_reusable(self):
        create_project_budget(
            self.organization,
            self.graph["project"],
            version_number=1,
        )
        self.assert_model_rejected(
            lambda: create_project_budget(
                self.organization,
                self.graph["project"],
                version_number=1,
            )
        )

        second_project = create_project(
            self.organization,
            self.graph["entity"],
            code="BUDGET-MODEL-SECOND-PROJECT",
        )
        reusable = create_project_budget(
            self.organization,
            second_project,
            version_number=1,
        )
        self.assertEqual(reusable.version_number, 1)

    def test_database_constraint_allows_only_one_active_budget_per_project(self):
        first = create_project_budget(
            self.organization,
            self.graph["project"],
            version_number=1,
        )
        second = create_project_budget(
            self.organization,
            self.graph["project"],
            version_number=2,
        )
        ProjectBudget.objects.filter(pk=first.pk).update(
            status=ProjectBudget.Status.ACTIVE
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProjectBudget.objects.filter(pk=second.pk).update(
                    status=ProjectBudget.Status.ACTIVE
                )

    def test_budget_line_requires_the_budget_project_assignment_graph(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        second_project = create_project(
            self.organization,
            self.graph["entity"],
            code="BUDGET-LINE-SECOND-PROJECT",
        )
        second_phase = create_phase(
            self.organization,
            second_project,
            code="BUDGET-LINE-SECOND-PHASE",
        )
        second_assignment = create_project_cost_code(
            self.organization,
            second_project,
            second_phase,
            self.graph["cost_code"],
        )

        invalid_lines = (
            (self.organization, budget, second_assignment),
            (self.organization, budget, self.foreign_graph["assignment"]),
            (
                self.foreign_organization,
                budget,
                self.graph["assignment"],
            ),
        )
        for organization, selected_budget, assignment in invalid_lines:
            with self.subTest(assignment=assignment.pk):
                self.assert_model_rejected(
                    lambda organization=organization,
                    selected_budget=selected_budget,
                    assignment=assignment: create_budget_line(
                        organization,
                        selected_budget,
                        assignment,
                    )
                )

    def test_duplicate_budget_assignment_line_is_rejected(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        create_budget_line(
            self.organization,
            budget,
            self.graph["assignment"],
        )
        self.assert_model_rejected(
            lambda: create_budget_line(
                self.organization,
                budget,
                self.graph["assignment"],
            )
        )

    def test_negative_and_non_finite_money_values_are_rejected(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        for field, value in (
            ("original_amount", Decimal("-0.01")),
            ("original_amount", Decimal("NaN")),
            ("original_amount", Decimal("Infinity")),
            ("original_amount", Decimal("-Infinity")),
            ("forecast_to_complete", Decimal("-0.01")),
            ("forecast_to_complete", Decimal("NaN")),
            ("forecast_to_complete", Decimal("Infinity")),
        ):
            with self.subTest(field=field, value=str(value)):
                self.assert_model_rejected(
                    lambda field=field, value=value: create_budget_line(
                        self.organization,
                        budget,
                        self.graph["assignment"],
                        **{field: value},
                    )
                )

    def test_large_decimal_amount_round_trips_without_float_loss(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        # SQLite stores DecimalField values through NUMERIC affinity; stay
        # below its binary-float cent precision here. PostgreSQL coverage
        # separately exercises the full large-project precision.
        amount = Decimal("9876543210.12")
        line = create_budget_line(
            self.organization,
            budget,
            self.graph["assignment"],
            original_amount=amount,
        )
        line.refresh_from_db()

        self.assertIsInstance(line.original_amount, Decimal)
        self.assertEqual(line.original_amount, amount)

    def test_deactivated_catalog_code_preserves_historical_budget_line(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        line = create_budget_line(
            self.organization,
            budget,
            self.graph["assignment"],
            original_amount="250000.00",
        )
        self.graph["cost_code"].is_active = False
        self.graph["cost_code"].save()

        line.refresh_from_db()
        self.assertEqual(line.project_cost_code, self.graph["assignment"])
        self.assertEqual(line.original_amount, Decimal("250000.00"))

    def test_calculated_rollups_are_not_stored_columns(self):
        stored_fields = {
            field.name for field in BudgetLine._meta.get_fields()
        }
        self.assertTrue(
            {
                "original_amount",
                "forecast_to_complete",
            }.issubset(stored_fields)
        )
        self.assertTrue(
            {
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
            }.isdisjoint(stored_fields)
        )

    def test_project_currency_cannot_change_after_a_budget_exists(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        create_budget_line(
            self.organization,
            budget,
            self.graph["assignment"],
            original_amount="1234.56",
        )
        summary_before = build_budget_summary(budget)

        self.graph["project"].currency = "CAD"
        self.assert_model_rejected(self.graph["project"].save)

        self.graph["project"].refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(self.graph["project"].currency, "USD")
        self.assertEqual(budget.currency, "USD")
        self.assertEqual(build_budget_summary(budget), summary_before)

    def test_budget_cannot_move_to_another_project_after_creation(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        line = create_budget_line(
            self.organization,
            budget,
            self.graph["assignment"],
            original_amount="2222.22",
        )
        second_project = create_project(
            self.organization,
            self.graph["entity"],
            code="BUDGET-IMMUTABLE-SECOND-PROJECT",
            currency="USD",
        )
        summary_before = build_budget_summary(budget)
        original_project_id = budget.project_id

        budget.project = second_project
        self.assert_model_rejected(budget.save)

        budget.refresh_from_db()
        line.refresh_from_db()
        self.assertEqual(budget.project_id, original_project_id)
        self.assertEqual(line.budget_id, budget.pk)
        self.assertEqual(build_budget_summary(budget), summary_before)

    def test_phase_cannot_move_projects_while_any_assignment_references_it(self):
        second_project = create_project(
            self.organization,
            self.graph["entity"],
            code="PHASE-ASSIGNMENT-GUARD-PROJECT",
        )
        phase = self.graph["phase"]
        assignment = self.graph["assignment"]
        original_project_id = phase.project_id
        self.assertFalse(BudgetLine.objects.filter(
            project_cost_code=assignment
        ).exists())

        phase.project = second_project
        self.assert_model_rejected(phase.save)

        phase.refresh_from_db()
        assignment.refresh_from_db()
        self.assertEqual(phase.project_id, original_project_id)
        self.assertEqual(assignment.phase_id, phase.pk)
        self.assertEqual(assignment.project_id, original_project_id)

    def test_referenced_assignment_identity_and_phase_project_are_immutable(self):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
        )
        line = create_budget_line(
            self.organization,
            budget,
            self.graph["assignment"],
            original_amount="7654.32",
        )
        second_project = create_project(
            self.organization,
            self.graph["entity"],
            code="BUDGET-GUARD-SECOND-PROJECT",
        )
        second_phase = create_phase(
            self.organization,
            second_project,
            code="BUDGET-GUARD-SECOND-PHASE",
        )
        same_project_phase = create_phase(
            self.organization,
            self.graph["project"],
            code="BUDGET-GUARD-SAME-PROJECT-PHASE",
            sort_order=20,
        )
        alternate_cost_code = create_cost_code(
            self.organization,
            code="BUDGET-GUARD-ALTERNATE-CODE",
            sort_order=20,
        )
        summary_before = build_budget_summary(budget)
        assignment = self.graph["assignment"]
        original_identity = (
            assignment.project_id,
            assignment.phase_id,
            assignment.cost_code_id,
        )

        assignment.phase = same_project_phase
        self.assert_model_rejected(assignment.save)
        assignment.refresh_from_db()

        assignment.cost_code = alternate_cost_code
        self.assert_model_rejected(assignment.save)
        assignment.refresh_from_db()

        assignment.project = second_project
        assignment.phase = second_phase
        self.assert_model_rejected(assignment.save)
        assignment.refresh_from_db()

        self.graph["phase"].project = second_project
        self.assert_model_rejected(self.graph["phase"].save)

        assignment.refresh_from_db()
        self.graph["phase"].refresh_from_db()
        line.refresh_from_db()
        self.assertEqual(
            (
                assignment.project_id,
                assignment.phase_id,
                assignment.cost_code_id,
            ),
            original_identity,
        )
        self.assertEqual(
            self.graph["phase"].project_id,
            self.graph["project"].pk,
        )
        self.assertEqual(line.project_cost_code_id, assignment.pk)
        self.assertEqual(build_budget_summary(budget), summary_before)
