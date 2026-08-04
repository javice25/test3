from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from core.tests.helpers import verified_user, workspace_for
from cost_control.models import (
    CommitmentLine,
    ProjectCommitment,
    Vendor,
    VendorContact,
)
from cost_control.services.commitments import execute_commitment

from .helpers import (
    create_commitment_line,
    create_cost_code,
    create_foundation_graph,
    create_phase,
    create_project,
    create_project_commitment,
    create_project_cost_code,
    create_vendor,
    create_vendor_contact,
)


class VendorCommitmentModelTests(TestCase):
    def setUp(self):
        self.owner = verified_user("vendor-model-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Vendor Model Workspace",
        )
        self.foreign_owner = verified_user(
            "vendor-model-foreign@example.com"
        )
        self.foreign_organization = workspace_for(
            self.foreign_owner,
            "Foreign Vendor Model Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="VENDOR-MODEL",
        )
        self.foreign_graph = create_foundation_graph(
            self.foreign_organization,
            stem="FOREIGN-VENDOR-MODEL",
        )
        self.vendor = create_vendor(
            self.organization,
            self.owner,
            vendor_code="VENDOR-MODEL-1",
        )
        self.foreign_vendor = create_vendor(
            self.foreign_organization,
            self.foreign_owner,
            vendor_code="FOREIGN-VENDOR-MODEL-1",
        )

    def assert_model_rejected(self, callback):
        with self.assertRaises((ValidationError, IntegrityError, ValueError)):
            with transaction.atomic():
                callback()

    def test_new_models_are_explicitly_organization_scoped(self):
        contact = create_vendor_contact(
            self.organization,
            self.vendor,
            self.owner,
        )
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
        )
        line = create_commitment_line(
            self.organization,
            commitment,
            self.graph["assignment"],
            self.owner,
        )
        foreign_contact = create_vendor_contact(
            self.foreign_organization,
            self.foreign_vendor,
            self.foreign_owner,
        )
        foreign_commitment = create_project_commitment(
            self.foreign_organization,
            self.foreign_graph["project"],
            self.foreign_vendor,
            self.foreign_owner,
        )
        foreign_line = create_commitment_line(
            self.foreign_organization,
            foreign_commitment,
            self.foreign_graph["assignment"],
            self.foreign_owner,
        )

        for model, own_object, other_object in (
            (Vendor, self.vendor, self.foreign_vendor),
            (VendorContact, contact, foreign_contact),
            (ProjectCommitment, commitment, foreign_commitment),
            (CommitmentLine, line, foreign_line),
        ):
            with self.subTest(model=model.__name__):
                scoped = model.objects.for_org(self.organization)
                self.assertEqual(
                    list(scoped.filter(pk=own_object.pk)),
                    [own_object],
                )
                self.assertFalse(
                    scoped.filter(pk=other_object.pk).exists()
                )

    def test_vendor_and_contact_fields_are_normalized(self):
        vendor = create_vendor(
            self.organization,
            self.owner,
            vendor_code="  trade-22  ",
            legal_name="  Trade Partners LLC  ",
            display_name="   ",
            email="  AP@Example.COM  ",
            country=" us ",
            tax_id_last_four=" 1234 ",
        )
        contact = create_vendor_contact(
            self.organization,
            vendor,
            self.owner,
            first_name="  Avery  ",
            last_name="  Stone  ",
            email="  AVERY@Example.COM  ",
        )

        self.assertEqual(vendor.vendor_code, "TRADE-22")
        self.assertEqual(vendor.legal_name, "Trade Partners LLC")
        self.assertEqual(vendor.display_name, "Trade Partners LLC")
        self.assertEqual(vendor.email, "ap@example.com")
        self.assertEqual(vendor.country, "US")
        self.assertEqual(vendor.tax_id_last_four, "1234")
        self.assertEqual(contact.first_name, "Avery")
        self.assertEqual(contact.last_name, "Stone")
        self.assertEqual(contact.email, "avery@example.com")

    def test_vendor_code_validation_is_tenant_scoped(self):
        self.assert_model_rejected(
            lambda: create_vendor(
                self.organization,
                self.owner,
                vendor_code=" vendor-model-1 ",
            )
        )
        reusable = create_vendor(
            self.foreign_organization,
            self.foreign_owner,
            vendor_code="VENDOR-MODEL-1",
        )
        self.assertEqual(reusable.organization, self.foreign_organization)

        for invalid_tax_value in ("123", "12345", "12A4"):
            with self.subTest(tax_id_last_four=invalid_tax_value):
                self.assert_model_rejected(
                    lambda invalid_tax_value=invalid_tax_value: create_vendor(
                        self.organization,
                        self.owner,
                        vendor_code=f"TAX-{invalid_tax_value}",
                        tax_id_last_four=invalid_tax_value,
                    )
                )

        self.assert_model_rejected(
            lambda: create_vendor(
                self.organization,
                self.foreign_owner,
                vendor_code="WRONG-ACTOR",
            )
        )

    def test_contact_tenant_and_primary_invariants_are_enforced(self):
        primary = create_vendor_contact(
            self.organization,
            self.vendor,
            self.owner,
            is_primary=True,
        )
        self.assertTrue(primary.is_primary)
        self.assert_model_rejected(
            lambda: create_vendor_contact(
                self.organization,
                self.vendor,
                self.owner,
                first_name="Second",
                is_primary=True,
            )
        )
        self.assert_model_rejected(
            lambda: create_vendor_contact(
                self.organization,
                self.vendor,
                self.owner,
                first_name="Inactive",
                is_primary=True,
                is_active=False,
            )
        )
        self.assert_model_rejected(
            lambda: create_vendor_contact(
                self.organization,
                self.foreign_vendor,
                self.owner,
            )
        )
        self.assert_model_rejected(
            lambda: create_vendor_contact(
                self.foreign_organization,
                self.vendor,
                self.foreign_owner,
            )
        )

    def test_commitment_number_currency_and_graph_are_validated(self):
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
            commitment_number="  sub-001  ",
        )
        self.assertEqual(commitment.commitment_number, "SUB-001")
        self.assertEqual(commitment.currency, "USD")
        self.assert_model_rejected(
            lambda: create_project_commitment(
                self.organization,
                self.graph["project"],
                self.vendor,
                self.owner,
                commitment_number="sub-001",
            )
        )
        self.assert_model_rejected(
            lambda: create_project_commitment(
                self.organization,
                self.graph["project"],
                self.vendor,
                self.owner,
                commitment_number="EUR-COMMITMENT",
                currency="EUR",
            )
        )
        self.assert_model_rejected(
            lambda: create_project_commitment(
                self.organization,
                self.graph["project"],
                self.foreign_vendor,
                self.owner,
                commitment_number="FOREIGN-VENDOR",
            )
        )
        self.assert_model_rejected(
            lambda: create_project_commitment(
                self.organization,
                self.foreign_graph["project"],
                self.vendor,
                self.owner,
                commitment_number="FOREIGN-PROJECT",
            )
        )

        second_project = create_project(
            self.organization,
            self.graph["entity"],
            code="VENDOR-MODEL-SECOND-PROJECT",
        )
        reusable = create_project_commitment(
            self.organization,
            second_project,
            self.vendor,
            self.owner,
            commitment_number="SUB-001",
        )
        self.assertEqual(reusable.project, second_project)

    def test_inactive_vendor_cannot_receive_a_new_commitment(self):
        self.vendor.is_active = False
        self.vendor.save()

        self.assert_model_rejected(
            lambda: create_project_commitment(
                self.organization,
                self.graph["project"],
                self.vendor,
                self.owner,
            )
        )

    def test_line_amount_is_server_calculated_with_decimal_rounding(self):
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
        )
        half_cent = create_commitment_line(
            self.organization,
            commitment,
            self.graph["assignment"],
            self.owner,
            line_number=1,
            quantity=Decimal("1.0000"),
            unit_cost=Decimal("10.0050"),
            amount=Decimal("999999.99"),
        )
        rounded_up = create_commitment_line(
            self.organization,
            commitment,
            self.graph["assignment"],
            self.owner,
            line_number=2,
            quantity=Decimal("1.0000"),
            unit_cost=Decimal("10.0150"),
        )

        self.assertIsInstance(half_cent.amount, Decimal)
        self.assertEqual(half_cent.amount, Decimal("10.01"))
        self.assertEqual(rounded_up.amount, Decimal("10.02"))
        commitment.refresh_from_db()
        self.assertEqual(commitment.current_amount, Decimal("20.03"))

        half_cent.unit_cost = Decimal("20.0050")
        half_cent.save(update_fields=["unit_cost"])
        half_cent.refresh_from_db()
        commitment.refresh_from_db()
        self.assertEqual(half_cent.amount, Decimal("20.01"))
        self.assertEqual(commitment.current_amount, Decimal("30.03"))

    def test_stale_instances_cannot_delete_executed_financial_history(self):
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
        )
        line = create_commitment_line(
            self.organization,
            commitment,
            self.graph["assignment"],
            self.owner,
        )
        stale_commitment = ProjectCommitment.objects.get(pk=commitment.pk)
        stale_line = CommitmentLine.objects.select_related(
            "commitment"
        ).get(pk=line.pk)
        execute_commitment(
            organization=self.organization,
            actor=self.owner,
            commitment=commitment,
        )

        self.assert_model_rejected(stale_line.delete)
        self.assert_model_rejected(stale_commitment.delete)
        self.assertTrue(CommitmentLine.objects.filter(pk=line.pk).exists())
        self.assertTrue(
            ProjectCommitment.objects.filter(pk=commitment.pk).exists()
        )
        self.assert_model_rejected(
            lambda: CommitmentLine.objects.filter(pk=line.pk).delete()
        )

        empty_draft = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
            commitment_number="DELETABLE-DRAFT",
        )
        empty_draft_id = empty_draft.pk
        empty_draft.delete()
        self.assertFalse(
            ProjectCommitment.objects.filter(pk=empty_draft_id).exists()
        )

    def test_line_rejects_invalid_decimal_values(self):
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
        )
        invalid_values = (
            {"quantity": Decimal("0")},
            {"quantity": Decimal("-0.0001")},
            {"quantity": 1.5},
            {"unit_cost": Decimal("-0.0001")},
            {"unit_cost": Decimal("NaN")},
            {"unit_cost": 2.5},
        )
        for index, values in enumerate(invalid_values, start=1):
            with self.subTest(values=values):
                self.assert_model_rejected(
                    lambda index=index, values=values: (
                        create_commitment_line(
                            self.organization,
                            commitment,
                            self.graph["assignment"],
                            self.owner,
                            line_number=index,
                            sync_commitment_total=False,
                            **values,
                        )
                    )
                )

    def test_line_rejects_cross_project_cross_tenant_and_inactive_codes(self):
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
        )
        second_project = create_project(
            self.organization,
            self.graph["entity"],
            code="LINE-GRAPH-SECOND-PROJECT",
        )
        second_phase = create_phase(
            self.organization,
            second_project,
            code="LINE-GRAPH-SECOND-PHASE",
        )
        second_assignment = create_project_cost_code(
            self.organization,
            second_project,
            second_phase,
            self.graph["cost_code"],
        )

        for index, assignment in enumerate(
            (second_assignment, self.foreign_graph["assignment"]),
            start=1,
        ):
            with self.subTest(assignment=assignment.pk):
                self.assert_model_rejected(
                    lambda index=index, assignment=assignment: (
                        create_commitment_line(
                            self.organization,
                            commitment,
                            assignment,
                            self.owner,
                            line_number=index,
                            sync_commitment_total=False,
                        )
                    )
                )

        self.graph["assignment"].is_active = False
        self.graph["assignment"].save()
        self.assert_model_rejected(
            lambda: create_commitment_line(
                self.organization,
                commitment,
                self.graph["assignment"],
                self.owner,
                line_number=3,
                sync_commitment_total=False,
            )
        )

    def test_project_currency_is_immutable_after_commitment_history(self):
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
        )
        original_project_id = commitment.project_id
        self.graph["project"].currency = "CAD"

        self.assert_model_rejected(self.graph["project"].save)

        self.graph["project"].refresh_from_db()
        commitment.refresh_from_db()
        self.assertEqual(self.graph["project"].currency, "USD")
        self.assertEqual(commitment.currency, "USD")
        self.assertEqual(commitment.project_id, original_project_id)

    def test_project_cost_code_identity_is_immutable_after_line_history(self):
        commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
        )
        line = create_commitment_line(
            self.organization,
            commitment,
            self.graph["assignment"],
            self.owner,
        )
        alternate_phase = create_phase(
            self.organization,
            self.graph["project"],
            code="LINE-HISTORY-ALTERNATE-PHASE",
        )
        alternate_cost_code = create_cost_code(
            self.organization,
            code="LINE-HISTORY-ALTERNATE-CODE",
        )
        assignment = self.graph["assignment"]
        original_identity = (
            assignment.project_id,
            assignment.phase_id,
            assignment.cost_code_id,
        )

        assignment.phase = alternate_phase
        self.assert_model_rejected(assignment.save)
        assignment.refresh_from_db()
        assignment.cost_code = alternate_cost_code
        self.assert_model_rejected(assignment.save)

        assignment.refresh_from_db()
        line.refresh_from_db()
        self.assertEqual(
            (
                assignment.project_id,
                assignment.phase_id,
                assignment.cost_code_id,
            ),
            original_identity,
        )
        self.assertEqual(line.project_cost_code_id, assignment.pk)
