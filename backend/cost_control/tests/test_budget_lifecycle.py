from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from core.models import AuditEvent
from core.tests.helpers import verified_user, workspace_for
from cost_control.models import BudgetLine, ProjectBudget
from cost_control.services.budget import (
    BudgetConflict,
    activate_budget,
    archive_budget,
    bulk_upsert_budget_lines,
    create_budget,
    create_budget_line,
    deactivate_budget_line,
    update_budget_line_forecast,
    update_draft_budget,
    update_draft_budget_line,
)

from .helpers import (
    create_budget_line as create_budget_line_fixture,
    create_foundation_graph,
    create_project_budget,
)


class LivingBudgetLifecycleTests(TestCase):
    def setUp(self):
        self.owner = verified_user("budget-lifecycle-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Budget Lifecycle Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="BUDGET-LIFECYCLE",
        )

    def budget(self, *, version_number=1, with_line=True):
        budget = create_project_budget(
            self.organization,
            self.graph["project"],
            version_number=version_number,
        )
        if with_line:
            create_budget_line_fixture(
                self.organization,
                budget,
                self.graph["assignment"],
                original_amount="1000.00",
            )
        return budget

    def assert_conflict(self, callback):
        with self.assertRaises((BudgetConflict, ValidationError)) as error:
            callback()
        if isinstance(error.exception, BudgetConflict):
            self.assertTrue(error.exception.code)
            self.assertTrue(str(error.exception))

    def audit(self, event_type, target):
        return AuditEvent.objects.get(
            event_type=event_type,
            object_id=str(target.pk),
        )

    def test_budget_creation_is_draft_tenant_bound_and_audited(self):
        budget = create_budget(
            organization=self.organization,
            actor=self.owner,
            project=self.graph["project"],
            name="Development Budget",
            version_number=1,
            currency="USD",
            notes="Initial underwriting baseline.",
        )

        self.assertEqual(budget.organization, self.organization)
        self.assertEqual(budget.project, self.graph["project"])
        self.assertEqual(budget.status, ProjectBudget.Status.DRAFT)
        event = self.audit("budget.created", budget)
        self.assertEqual(event.organization, self.organization)
        self.assertEqual(event.actor, self.owner)
        self.assertEqual(event.object_type, "cost_control.projectbudget")

    def test_draft_metadata_and_original_amount_are_editable_and_audited(self):
        budget = self.budget()
        line = budget.lines.get()

        updated_budget = update_draft_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
            name="Approved Working Draft",
            notes="Ready for owner review.",
        )
        updated_line = update_draft_budget_line(
            organization=self.organization,
            actor=self.owner,
            line=line,
            original_amount=Decimal("1250.00"),
            notes="Owner revision.",
        )

        self.assertEqual(updated_budget.name, "Approved Working Draft")
        self.assertEqual(updated_line.original_amount, Decimal("1250.00"))
        event = self.audit("budget_line.original_amount_changed", line)
        self.assertEqual(
            event.metadata["before"]["original_amount"],
            "1000.00",
        )
        self.assertEqual(
            event.metadata["after"]["original_amount"],
            "1250.00",
        )

    def test_line_creation_and_deactivation_are_soft_and_audited(self):
        budget = self.budget(with_line=False)
        line = create_budget_line(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
            project_cost_code=self.graph["assignment"],
            original_amount=Decimal("700.00"),
            forecast_to_complete=None,
            notes="Created through service.",
            sort_order=10,
        )
        self.audit("budget_line.created", line)

        deactivated = deactivate_budget_line(
            organization=self.organization,
            actor=self.owner,
            line=line,
        )

        self.assertFalse(deactivated.is_active)
        self.assertTrue(BudgetLine.objects.filter(pk=line.pk).exists())
        event = self.audit("budget_line.deactivated", line)
        self.assertEqual(event.metadata["before"]["is_active"], True)
        self.assertEqual(event.metadata["after"]["is_active"], False)

    def test_activation_requires_at_least_one_active_line(self):
        empty_budget = self.budget(with_line=False)
        self.assert_conflict(
            lambda: activate_budget(
                organization=self.organization,
                actor=self.owner,
                budget=empty_budget,
            )
        )

        inactive_budget = self.budget(version_number=2)
        BudgetLine.objects.filter(budget=inactive_budget).update(
            is_active=False
        )
        self.assert_conflict(
            lambda: activate_budget(
                organization=self.organization,
                actor=self.owner,
                budget=inactive_budget,
            )
        )

    def test_activation_records_actor_time_and_audit(self):
        budget = self.budget()
        activated = activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
        )

        self.assertEqual(activated.status, ProjectBudget.Status.ACTIVE)
        self.assertEqual(activated.activated_by, self.owner)
        self.assertIsNotNone(activated.activated_at)
        event = self.audit("budget.activated", budget)
        self.assertEqual(event.metadata["before"]["status"], "draft")
        self.assertEqual(event.metadata["after"]["status"], "active")

    def test_only_one_budget_can_be_activated_for_a_project(self):
        first = self.budget(version_number=1)
        second = self.budget(version_number=2)
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=first,
        )

        self.assert_conflict(
            lambda: activate_budget(
                organization=self.organization,
                actor=self.owner,
                budget=second,
            )
        )
        self.assertEqual(
            ProjectBudget.objects.filter(
                project=self.graph["project"],
                status=ProjectBudget.Status.ACTIVE,
            ).count(),
            1,
        )

    def test_active_budget_locks_original_metadata_and_line_structure(self):
        budget = self.budget()
        line = budget.lines.get()
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
        )

        rejected_operations = (
            lambda: update_draft_budget(
                organization=self.organization,
                actor=self.owner,
                budget=budget,
                name="Should not change",
            ),
            lambda: update_draft_budget_line(
                organization=self.organization,
                actor=self.owner,
                line=line,
                original_amount=Decimal("1.00"),
            ),
            lambda: create_budget_line(
                organization=self.organization,
                actor=self.owner,
                budget=budget,
                project_cost_code=self.graph["assignment"],
                original_amount=Decimal("1.00"),
            ),
            lambda: deactivate_budget_line(
                organization=self.organization,
                actor=self.owner,
                line=line,
            ),
        )
        for operation in rejected_operations:
            with self.subTest(operation=operation):
                self.assert_conflict(operation)

        line.refresh_from_db()
        budget.refresh_from_db()
        self.assertEqual(line.original_amount, Decimal("1000.00"))
        self.assertEqual(budget.name, "Working Budget")

    def test_forecast_update_requires_active_budget_and_nonblank_reason(self):
        budget = self.budget()
        line = budget.lines.get()
        self.assert_conflict(
            lambda: update_budget_line_forecast(
                organization=self.organization,
                actor=self.owner,
                line=line,
                forecast_to_complete=Decimal("900.00"),
                reason="Updated vendor estimate.",
            )
        )
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
        )
        for reason in ("", "   "):
            with self.subTest(reason=reason):
                self.assert_conflict(
                    lambda reason=reason: update_budget_line_forecast(
                        organization=self.organization,
                        actor=self.owner,
                        line=line,
                        forecast_to_complete=Decimal("900.00"),
                        reason=reason,
                    )
                )

    def test_active_forecast_update_records_before_after_reason_and_actor(self):
        budget = self.budget()
        line = budget.lines.get()
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
        )

        updated = update_budget_line_forecast(
            organization=self.organization,
            actor=self.owner,
            line=line,
            forecast_to_complete=Decimal("875.25"),
            reason="Updated subcontractor forecast.",
        )

        self.assertEqual(
            updated.forecast_to_complete,
            Decimal("875.25"),
        )
        event = self.audit("budget_line.forecast_changed", line)
        self.assertEqual(event.actor, self.owner)
        self.assertEqual(event.metadata["before"]["forecast_to_complete"], None)
        self.assertEqual(
            event.metadata["after"]["forecast_to_complete"],
            "875.25",
        )
        self.assertEqual(
            event.metadata["reason"],
            "Updated subcontractor forecast.",
        )

    def test_archive_requires_active_budget_and_reason_then_is_read_only(self):
        budget = self.budget()
        line = budget.lines.get()
        self.assert_conflict(
            lambda: archive_budget(
                organization=self.organization,
                actor=self.owner,
                budget=budget,
                reason="Superseded.",
            )
        )
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
        )
        self.assert_conflict(
            lambda: archive_budget(
                organization=self.organization,
                actor=self.owner,
                budget=budget,
                reason=" ",
            )
        )

        archived = archive_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
            reason="Superseded by a future approved version.",
        )

        self.assertEqual(archived.status, ProjectBudget.Status.ARCHIVED)
        self.assertEqual(archived.archived_by, self.owner)
        self.assertIsNotNone(archived.archived_at)
        event = self.audit("budget.archived", budget)
        self.assertEqual(
            event.metadata["reason"],
            "Superseded by a future approved version.",
        )
        self.assert_conflict(
            lambda: activate_budget(
                organization=self.organization,
                actor=self.owner,
                budget=budget,
            )
        )
        self.assert_conflict(
            lambda: update_draft_budget_line(
                organization=self.organization,
                actor=self.owner,
                line=line,
                notes="Should remain historical.",
            )
        )
        self.assert_conflict(
            lambda: update_budget_line_forecast(
                organization=self.organization,
                actor=self.owner,
                line=line,
                forecast_to_complete=Decimal("1.00"),
                reason="Should remain historical.",
            )
        )

    def test_bulk_upsert_is_draft_only_and_audits_created_and_changed_lines(self):
        budget = self.budget(with_line=False)
        result = bulk_upsert_budget_lines(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
            lines=[
                {
                    "project_cost_code": self.graph["assignment"],
                    "original_amount": Decimal("400.00"),
                    "forecast_to_complete": None,
                    "notes": "Initial bulk entry.",
                    "sort_order": 10,
                }
            ],
        )
        line = BudgetLine.objects.get(budget=budget)
        self.assertTrue(result)
        self.audit("budget_line.created", line)

        bulk_upsert_budget_lines(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
            lines=[
                {
                    "project_cost_code": self.graph["assignment"],
                    "original_amount": Decimal("450.00"),
                    "notes": "Updated bulk entry.",
                    "sort_order": 20,
                }
            ],
        )
        line.refresh_from_db()
        self.assertEqual(line.original_amount, Decimal("450.00"))
        self.audit("budget_line.original_amount_changed", line)

        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=budget,
        )
        self.assert_conflict(
            lambda: bulk_upsert_budget_lines(
                organization=self.organization,
                actor=self.owner,
                budget=budget,
                lines=[],
            )
        )
