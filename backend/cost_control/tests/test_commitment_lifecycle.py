from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from core.models import AuditEvent
from core.tests.helpers import verified_user, workspace_for
from cost_control.models import CommitmentLine, ProjectCommitment
from cost_control.services.commitments import (
    CommitmentConflict,
    add_commitment_line,
    create_draft_commitment,
    deactivate_commitment_line,
    execute_commitment,
    get_commitment_financial_summary,
    update_commitment_line,
    update_draft_commitment,
    void_commitment,
)

from .helpers import (
    create_cost_code,
    create_foundation_graph,
    create_project_cost_code,
    create_vendor,
)


class CommitmentLifecycleTests(TestCase):
    def setUp(self):
        self.owner = verified_user("commitment-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Commitment Lifecycle Workspace",
        )
        self.foreign_owner = verified_user(
            "commitment-foreign-owner@example.com"
        )
        self.foreign_organization = workspace_for(
            self.foreign_owner,
            "Foreign Commitment Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="COMMITMENT-LIFECYCLE",
        )
        self.foreign_graph = create_foundation_graph(
            self.foreign_organization,
            stem="FOREIGN-COMMITMENT-LIFECYCLE",
        )
        self.vendor = create_vendor(
            self.organization,
            self.owner,
            vendor_code="COMMITMENT-VENDOR",
        )
        self.foreign_vendor = create_vendor(
            self.foreign_organization,
            self.foreign_owner,
            vendor_code="FOREIGN-COMMITMENT-VENDOR",
        )
        self.next_commitment_number = 1

    def create_draft(self, **overrides):
        number = overrides.pop(
            "commitment_number",
            f"COM-{self.next_commitment_number:03d}",
        )
        self.next_commitment_number += 1
        values = {
            "organization": self.organization,
            "actor": self.owner,
            "project": self.graph["project"],
            "vendor": self.vendor,
            "commitment_number": number,
            "title": f"{number} Construction Contract",
            "commitment_type": ProjectCommitment.Type.SUBCONTRACT,
            "currency": self.graph["project"].currency,
            "retention_percent": Decimal("5.00"),
        }
        values.update(overrides)
        return create_draft_commitment(**values)

    def add_line(
        self,
        commitment,
        *,
        line_number=1,
        quantity=Decimal("1.0000"),
        unit_cost=Decimal("100.0000"),
        **overrides,
    ):
        values = {
            "organization": self.organization,
            "actor": self.owner,
            "commitment": commitment,
            "project_cost_code": self.graph["assignment"],
            "line_number": line_number,
            "description": f"Commitment line {line_number}",
            "quantity": quantity,
            "unit_cost": unit_cost,
        }
        values.update(overrides)
        return add_commitment_line(**values)

    def audit(self, event_type, target):
        return AuditEvent.objects.get(
            event_type=event_type,
            object_id=str(target.pk),
        )

    def test_create_and_add_line_calculate_totals_and_audit(self):
        commitment = self.create_draft(
            commitment_number="  sub-100  ",
        )
        line = self.add_line(
            commitment,
            quantity=Decimal("2.5000"),
            unit_cost=Decimal("10.0150"),
        )

        commitment.refresh_from_db()
        line.refresh_from_db()
        self.assertEqual(commitment.commitment_number, "SUB-100")
        self.assertEqual(commitment.status, ProjectCommitment.Status.DRAFT)
        self.assertEqual(commitment.original_amount, Decimal("0.00"))
        self.assertEqual(line.amount, Decimal("25.04"))
        self.assertEqual(commitment.current_amount, Decimal("25.04"))

        created = self.audit("commitment.created", commitment)
        self.assertEqual(created.organization, self.organization)
        self.assertEqual(created.actor, self.owner)
        self.assertEqual(created.object_type, "cost_control.projectcommitment")
        added = self.audit("commitment_line.created", line)
        self.assertEqual(
            added.metadata["commitment_id"],
            str(commitment.pk),
        )
        self.assertEqual(added.metadata["after"]["amount"], "25.04")

    def test_tenant_and_project_graphs_are_revalidated_by_services(self):
        invalid_drafts = (
            {
                "project": self.foreign_graph["project"],
                "vendor": self.vendor,
            },
            {
                "project": self.graph["project"],
                "vendor": self.foreign_vendor,
            },
        )
        for values in invalid_drafts:
            with self.subTest(values=values):
                with self.assertRaises(ValidationError):
                    self.create_draft(**values)

        commitment = self.create_draft()
        with self.assertRaises(ValidationError):
            self.add_line(
                commitment,
                project_cost_code=self.foreign_graph["assignment"],
            )
        with self.assertRaises(ValidationError):
            execute_commitment(
                organization=self.foreign_organization,
                actor=self.foreign_owner,
                commitment=commitment,
            )
        with self.assertRaises(PermissionDenied):
            execute_commitment(
                organization=self.organization,
                actor=self.foreign_owner,
                commitment=commitment,
            )

        corrupted = self.create_draft()
        corrupted_line = self.add_line(corrupted)
        CommitmentLine.objects.filter(pk=corrupted_line.pk).update(
            organization=self.foreign_organization
        )
        with self.assertRaises(ValidationError) as error:
            execute_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=corrupted,
            )
        self.assertIn("lines", error.exception.message_dict)

    def test_update_and_deactivate_line_recalculate_active_total(self):
        commitment = self.create_draft()
        first = self.add_line(
            commitment,
            line_number=1,
            unit_cost=Decimal("100.00"),
        )
        second = self.add_line(
            commitment,
            line_number=2,
            quantity=Decimal("2.0000"),
            unit_cost=Decimal("50.00"),
        )
        commitment.refresh_from_db()
        self.assertEqual(commitment.current_amount, Decimal("200.00"))

        first = update_commitment_line(
            organization=self.organization,
            actor=self.owner,
            line=first,
            quantity=Decimal("1.5000"),
            unit_cost=Decimal("80.00"),
        )
        commitment.refresh_from_db()
        self.assertEqual(first.amount, Decimal("120.00"))
        self.assertEqual(commitment.current_amount, Decimal("220.00"))
        updated = self.audit("commitment_line.updated", first)
        self.assertEqual(updated.metadata["before"]["amount"], "100.00")
        self.assertEqual(updated.metadata["after"]["amount"], "120.00")

        deactivate_commitment_line(
            organization=self.organization,
            actor=self.owner,
            line=second,
        )
        commitment.refresh_from_db()
        second.refresh_from_db()
        self.assertFalse(second.is_active)
        self.assertEqual(commitment.current_amount, Decimal("120.00"))
        self.audit("commitment_line.deactivated", second)

    def test_draft_line_can_be_reassigned_only_within_its_project(self):
        commitment = self.create_draft()
        line = self.add_line(commitment)
        alternate_code = create_cost_code(
            self.organization,
            code="COMMITMENT-ALTERNATE-CODE",
        )
        alternate_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            alternate_code,
        )

        updated = update_commitment_line(
            organization=self.organization,
            actor=self.owner,
            line=line,
            project_cost_code=alternate_assignment,
        )
        self.assertEqual(
            updated.project_cost_code_id,
            alternate_assignment.pk,
        )
        with self.assertRaises(ValidationError):
            update_commitment_line(
                organization=self.organization,
                actor=self.owner,
                line=updated,
                project_cost_code=self.foreign_graph["assignment"],
            )
        event = AuditEvent.objects.get(
            event_type="commitment_line.updated",
            object_id=str(line.pk),
        )
        self.assertEqual(
            event.metadata["after"]["project_cost_code_id"],
            str(alternate_assignment.pk),
        )

    def test_execution_requires_an_active_positive_line(self):
        no_lines = self.create_draft()
        with self.assertRaises(ValidationError) as error:
            execute_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=no_lines,
            )
        self.assertIn("lines", error.exception.message_dict)

        inactive_only = self.create_draft()
        inactive_line = self.add_line(inactive_only)
        deactivate_commitment_line(
            organization=self.organization,
            actor=self.owner,
            line=inactive_line,
        )
        with self.assertRaises(ValidationError) as error:
            execute_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=inactive_only,
            )
        self.assertIn("lines", error.exception.message_dict)

        zero_total = self.create_draft()
        self.add_line(zero_total, unit_cost=Decimal("0.0000"))
        with self.assertRaises(ValidationError) as error:
            execute_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=zero_total,
            )
        self.assertIn("current_amount", error.exception.message_dict)

    def test_execution_uses_only_active_lines_and_records_final_values(self):
        commitment = self.create_draft()
        active_line = self.add_line(
            commitment,
            line_number=1,
            quantity=Decimal("3.0000"),
            unit_cost=Decimal("125.25"),
        )
        inactive_line = self.add_line(
            commitment,
            line_number=2,
            unit_cost=Decimal("999.99"),
        )
        deactivate_commitment_line(
            organization=self.organization,
            actor=self.owner,
            line=inactive_line,
        )

        executed = execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )

        self.assertEqual(executed.status, ProjectCommitment.Status.EXECUTED)
        self.assertEqual(active_line.amount, Decimal("375.75"))
        self.assertEqual(executed.original_amount, Decimal("375.75"))
        self.assertEqual(executed.current_amount, Decimal("375.75"))
        self.assertEqual(executed.executed_by, self.owner)
        self.assertIsNotNone(executed.executed_at)
        event = self.audit("commitment.executed", executed)
        self.assertEqual(event.metadata["active_line_count"], 1)
        self.assertEqual(event.metadata["after"]["original_amount"], "375.75")

        summary = get_commitment_financial_summary(
            organization=self.organization,
            actor=self.owner,
            commitment=executed,
        )
        self.assertEqual(summary["active_line_total"], Decimal("375.75"))
        self.assertEqual(summary["committed_amount"], Decimal("375.75"))

    def test_duplicate_execution_returns_stable_conflict(self):
        commitment = self.create_draft()
        self.add_line(commitment)
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )

        with self.assertRaises(CommitmentConflict) as error:
            execute_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=commitment,
            )
        self.assertEqual(error.exception.code, "commitment_already_executed")
        self.assertEqual(
            AuditEvent.objects.filter(
                event_type="commitment.executed",
                object_id=str(commitment.pk),
            ).count(),
            1,
        )

    def test_vendor_is_revalidated_at_execution(self):
        commitment = self.create_draft()
        self.add_line(commitment)
        self.vendor.is_active = False
        self.vendor.updated_by = self.owner
        self.vendor.save()

        with self.assertRaises(ValidationError) as error:
            execute_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=commitment,
            )
        self.assertIn("vendor", error.exception.message_dict)
        commitment.refresh_from_db()
        self.assertEqual(commitment.status, ProjectCommitment.Status.DRAFT)

    def test_executed_commitment_and_lines_are_immutable(self):
        commitment = self.create_draft()
        line = self.add_line(commitment)
        commitment = execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )

        blocked_operations = (
            lambda: update_draft_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=commitment,
                title="Changed after execution",
            ),
            lambda: update_commitment_line(
                organization=self.organization,
                actor=self.owner,
                line=line,
                unit_cost=Decimal("200.00"),
            ),
            lambda: deactivate_commitment_line(
                organization=self.organization,
                actor=self.owner,
                line=line,
            ),
            lambda: self.add_line(commitment, line_number=2),
        )
        for operation in blocked_operations:
            with self.subTest(operation=operation):
                with self.assertRaises(CommitmentConflict) as error:
                    operation()
                self.assertEqual(error.exception.code, "commitment_not_draft")

        commitment.title = "Direct model bypass"
        with self.assertRaises(ValidationError):
            commitment.save()
        commitment.refresh_from_db()
        line.unit_cost = Decimal("200.00")
        with self.assertRaises(ValidationError):
            line.save()
        line.refresh_from_db()
        self.assertEqual(commitment.title, "COM-001 Construction Contract")
        self.assertEqual(line.amount, Decimal("100.00"))

    def test_void_requires_reason_and_preserves_financial_history(self):
        draft = self.create_draft()
        with self.assertRaises(CommitmentConflict) as error:
            void_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=draft,
                reason="Draft cannot be voided.",
            )
        self.assertEqual(error.exception.code, "commitment_not_executed")

        line = self.add_line(draft, unit_cost=Decimal("425.50"))
        executed = execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=draft,
        )
        for reason in ("", "   "):
            with self.subTest(reason=reason):
                with self.assertRaises(ValidationError):
                    void_commitment(
                        organization=self.organization,
                        actor=self.owner,
                        commitment=executed,
                        reason=reason,
                    )

        voided = void_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=executed,
            reason="  Scope cancelled by owner.  ",
        )

        self.assertEqual(voided.status, ProjectCommitment.Status.VOID)
        self.assertEqual(voided.original_amount, Decimal("425.50"))
        self.assertEqual(voided.current_amount, Decimal("425.50"))
        self.assertEqual(voided.void_reason, "Scope cancelled by owner.")
        self.assertEqual(voided.voided_by, self.owner)
        self.assertIsNotNone(voided.voided_at)
        line.refresh_from_db()
        self.assertTrue(line.is_active)
        self.assertEqual(line.amount, Decimal("425.50"))

        event = self.audit("commitment.voided", voided)
        self.assertEqual(event.metadata["reason"], "Scope cancelled by owner.")
        self.assertEqual(event.metadata["before"]["current_amount"], "425.50")
        self.assertEqual(event.metadata["after"]["current_amount"], "425.50")
        summary = get_commitment_financial_summary(
            organization=self.organization,
            actor=self.owner,
            commitment=voided,
        )
        self.assertEqual(summary["active_line_total"], Decimal("425.50"))
        self.assertEqual(summary["committed_amount"], Decimal("0.00"))

    def test_duplicate_void_is_rejected_without_duplicate_audit(self):
        commitment = self.create_draft()
        self.add_line(commitment)
        commitment = execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )
        void_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
            reason="Cancelled.",
        )

        with self.assertRaises(CommitmentConflict) as error:
            void_commitment(
                organization=self.organization,
                actor=self.owner,
                commitment=commitment,
                reason="Second attempt.",
            )
        self.assertEqual(error.exception.code, "commitment_already_void")
        self.assertEqual(
            AuditEvent.objects.filter(
                event_type="commitment.voided",
                object_id=str(commitment.pk),
            ).count(),
            1,
        )
