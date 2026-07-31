from decimal import Decimal

from django.contrib.admin.sites import site
from django.core.exceptions import ValidationError as DjangoValidationError
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from core.ai_services import create_ai_analysis
from core.financial_services import (
    FINANCIAL_FORMULA_VERSION,
    _money,
    _ratio,
)
from core.models import (
    Acquisition,
    Approval,
    AuditEvent,
    FinancialScenario,
    Membership,
    Opportunity,
    StageRecord,
    StageTransition,
)
from core.tasks import execute_job

from .helpers import (
    parcel_payload,
    rent_scenario_payload,
    sell_scenario_payload,
    verified_user,
    workspace_for,
)


class FinancialScenarioTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("finance-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Financial Engine Development",
        )
        self.team_user = verified_user("finance-team@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.team_user,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.client.force_authenticate(self.owner)
        self.opportunity = self.create_opportunity()
        self.advance_to_finance(self.opportunity)

    def create_opportunity(self, *, name="Financial Opportunity"):
        response = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(name=name),
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )
        return Opportunity.objects.get(pk=response.data["id"])

    def advance_stage(self, opportunity, sequence):
        return self.client.post(
            reverse("opportunity-advance", args=[opportunity.pk]),
            {"from_stage": sequence},
            format="json",
        )

    def submit_stage(self, opportunity, sequence):
        return self.client.post(
            reverse(
                "opportunity-submit-approval",
                args=[opportunity.pk, sequence],
            ),
            {},
            format="json",
        )

    def approve_stage(self, opportunity, sequence):
        return self.client.post(
            reverse(
                "opportunity-approve-approval",
                args=[opportunity.pk, sequence],
            ),
            {"comment": "", "confirm_self_approval": True},
            format="json",
        )

    def advance_to_finance(self, opportunity, *, actor=None):
        actor = actor or opportunity.created_by or self.owner
        response = self.advance_stage(opportunity, 1)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        analysis, created = create_ai_analysis(
            opportunity=opportunity,
            actor=actor,
            idempotency_key=f"finance-test-ai-{opportunity.pk}",
            enqueue=False,
        )
        self.assertTrue(created)
        result = execute_job.apply(
            args=[str(analysis.job_id)],
            throw=False,
        )
        self.assertTrue(result.successful(), result.result)
        response = self.approve_stage(opportunity, 2)
        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )
        response = self.advance_stage(opportunity, 2)
        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )
        acquisition = self.client.post(
            reverse("acquisition-list"),
            {"opportunity": str(opportunity.pk)},
            format="json",
        )
        self.assertIn(
            acquisition.status_code,
            {status.HTTP_200_OK, status.HTTP_201_CREATED},
            acquisition.data,
        )
        Acquisition.objects.filter(pk=acquisition.data["id"]).update(
            status=Acquisition.Status.ACQUIRED,
            actual_closing_date=timezone.localdate(),
        )
        response = self.advance_stage(opportunity, 3)
        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.current_stage, 4)
        opportunity.stages.filter(sequence=4).update(
            status=StageRecord.Status.COMPLETED,
            completed_at=timezone.now(),
        )
        opportunity.stages.filter(sequence=5).update(
            status=StageRecord.Status.CURRENT,
            reached_at=timezone.now(),
        )
        opportunity.current_stage = 5
        opportunity.save(update_fields=["current_stage", "updated_at"])

    def create_scenario(self, payload=None, *, opportunity=None):
        opportunity = opportunity or self.opportunity
        payload = payload or rent_scenario_payload(opportunity.pk)
        return self.client.post(
            reverse("financial-scenario-list"),
            payload,
            format="json",
        )

    def scenario_action(self, scenario_id, action, data=None):
        return self.client.post(
            reverse(f"financial-scenario-{action}", args=[scenario_id]),
            data or {},
            format="json",
        )

    def create_and_select(self, payload=None):
        created = self.create_scenario(payload)
        self.assertEqual(
            created.status_code,
            status.HTTP_201_CREATED,
            created.data,
        )
        selected = self.scenario_action(created.data["id"], "select")
        self.assertEqual(
            selected.status_code,
            status.HTTP_200_OK,
            selected.data,
        )
        return selected

    def submit_and_approve(self, scenario_id, *, self_approval=True):
        approved = self.scenario_action(
            scenario_id,
            "approve",
            {
                "comment": "Owner-approved assumptions.",
                "confirm_self_approval": self_approval,
            },
        )
        self.assertEqual(
            approved.status_code,
            status.HTTP_200_OK,
            approved.data,
        )
        return approved

    def test_rent_calculation_matches_versioned_golden_fixture(self):
        response = self.create_scenario()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        expected = {
            "total_project_cost": "2670000.00",
            "gross_annual_rent": "360000.00",
            "effective_gross_income": "342000.00",
            "noi": "239400.00",
            "stabilized_value": "3990000.00",
            "annual_debt_service": "143892.13",
            "dscr": "1.6637",
            "projected_profit": "1320000.00",
            "margin": "33.0827",
            "return_on_cost": "49.4382",
            "ltv": "50.1253",
            "ltc": "74.9064",
        }
        for field, value in expected.items():
            with self.subTest(field=field):
                self.assertEqual(response.data[field], value)
        self.assertIsNone(response.data["gross_sell_out"])
        self.assertIsNone(response.data["net_sell_out"])
        self.assertEqual(
            response.data["formula_version"],
            FINANCIAL_FORMULA_VERSION,
        )
        self.assertEqual(len(response.data["calculation_hash"]), 64)
        scenario = FinancialScenario.objects.get(pk=response.data["id"])
        self.assertIsInstance(scenario.total_project_cost, Decimal)
        self.assertIsInstance(scenario.dscr, Decimal)

    def test_sell_calculation_matches_versioned_golden_fixture(self):
        response = self.create_scenario(
            sell_scenario_payload(self.opportunity.pk)
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        expected = {
            "total_project_cost": "2670000.00",
            "gross_sell_out": "4000000.00",
            "net_sell_out": "3760000.00",
            "projected_profit": "1090000.00",
            "margin": "28.9894",
            "return_on_cost": "40.8240",
        }
        for field, value in expected.items():
            with self.subTest(field=field):
                self.assertEqual(response.data[field], value)
        for field in (
            "gross_annual_rent",
            "effective_gross_income",
            "noi",
            "stabilized_value",
            "annual_debt_service",
            "dscr",
            "ltv",
            "ltc",
        ):
            self.assertIsNone(response.data[field])

    def test_backend_recalculates_edits_and_rejects_managed_field_tampering(self):
        created = self.create_scenario()
        scenario_id = created.data["id"]
        changed = self.client.patch(
            reverse("financial-scenario-detail", args=[scenario_id]),
            {"monthly_rent_per_unit": "3123.45"},
            format="json",
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK, changed.data)
        self.assertEqual(changed.data["gross_annual_rent"], "374814.00")
        self.assertNotEqual(
            changed.data["calculation_hash"],
            created.data["calculation_hash"],
        )
        for field, value in changed.data.items():
            if isinstance(value, str) and field not in {
                "name",
                "strategy",
                "status",
                "status_label",
                "formula_version",
                "calculation_hash",
                "created_by_email",
                "updated_by_email",
            }:
                self.assertNotIn("0000000000001", value)

        for protected_payload in (
            {"projected_profit": "999999999.00"},
            {"formula_version": "client-formula"},
            {"calculation_hash": "0" * 64},
            {"status": "approved"},
            {"created_by_email": "forged@example.com"},
        ):
            with self.subTest(payload=protected_payload):
                rejected = self.client.patch(
                    reverse(
                        "financial-scenario-detail",
                        args=[scenario_id],
                    ),
                    protected_payload,
                    format="json",
                )
                self.assertEqual(
                    rejected.status_code,
                    status.HTTP_400_BAD_REQUEST,
                    rejected.data,
                )

    def test_invalid_missing_negative_and_out_of_range_inputs_are_rejected(self):
        invalid_payloads = []
        missing = rent_scenario_payload(self.opportunity.pk)
        missing.pop("land_cost")
        invalid_payloads.append((missing, "land_cost"))
        negative = rent_scenario_payload(self.opportunity.pk)
        negative["infrastructure_cost"] = "-0.01"
        invalid_payloads.append((negative, "infrastructure_cost"))
        no_units = rent_scenario_payload(self.opportunity.pk)
        no_units["number_of_units"] = 0
        invalid_payloads.append((no_units, "number_of_units"))
        percentage = rent_scenario_payload(self.opportunity.pk)
        percentage["vacancy_rate"] = "100.0001"
        invalid_payloads.append((percentage, "vacancy_rate"))
        cap_rate = rent_scenario_payload(self.opportunity.pk)
        cap_rate["cap_rate"] = "0.0000"
        invalid_payloads.append((cap_rate, "cap_rate"))
        amortization = rent_scenario_payload(self.opportunity.pk)
        amortization["amortization_months"] = 0
        invalid_payloads.append((amortization, "amortization_months"))
        irrelevant = rent_scenario_payload(self.opportunity.pk)
        irrelevant["sale_price_per_unit"] = "400000.00"
        invalid_payloads.append((irrelevant, "sale_price_per_unit"))
        blank_name = rent_scenario_payload(self.opportunity.pk)
        blank_name["name"] = "   "
        invalid_payloads.append((blank_name, "name"))

        for payload, field in invalid_payloads:
            with self.subTest(field=field):
                response = self.create_scenario(payload)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                    response.data,
                )
                self.assertIn(field, response.data)

        for invalid_value in ("NaN", "Infinity", "-Infinity", "not-a-number", "1.001"):
            with self.subTest(monthly_rent_per_unit=invalid_value):
                payload = rent_scenario_payload(self.opportunity.pk)
                payload["monthly_rent_per_unit"] = invalid_value
                response = self.create_scenario(payload)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                    response.data,
                )
                self.assertIn("monthly_rent_per_unit", response.data)

    def test_zero_interest_amortization_uses_exact_decimal_branch(self):
        payload = rent_scenario_payload(
            self.opportunity.pk,
            name="Zero Interest",
        )
        payload["interest_rate"] = "0.0000"
        response = self.create_scenario(payload)
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )
        self.assertEqual(response.data["annual_debt_service"], "66666.67")
        self.assertEqual(response.data["dscr"], "3.5910")

    def test_zero_denominators_return_null_not_nan_or_infinity(self):
        rent_payload = rent_scenario_payload(self.opportunity.pk)
        rent_payload.update(
            {
                "vacancy_rate": "100.0000",
                "loan_amount": "0.00",
            }
        )
        rent = self.create_scenario(rent_payload)
        self.assertEqual(rent.status_code, status.HTTP_201_CREATED, rent.data)
        self.assertEqual(rent.data["annual_debt_service"], "0.00")
        self.assertIsNone(rent.data["dscr"])
        self.assertIsNone(rent.data["margin"])
        self.assertIsNone(rent.data["ltv"])

        sell_payload = sell_scenario_payload(
            self.opportunity.pk,
            name="Zero Net Sell",
        )
        sell_payload["selling_cost_percentage"] = "100.0000"
        sell = self.create_scenario(sell_payload)
        self.assertEqual(sell.status_code, status.HTTP_201_CREATED, sell.data)
        self.assertEqual(sell.data["net_sell_out"], "0.00")
        self.assertIsNone(sell.data["margin"])

        for response_data in (rent.data, sell.data):
            for value in response_data.values():
                if isinstance(value, str):
                    self.assertNotIn(
                        value.strip().lower(),
                        {"nan", "infinity", "-infinity", "undefined"},
                    )
        self.assertEqual(format(_money(Decimal("-0.001")), "f"), "0.00")
        self.assertEqual(format(_ratio(Decimal("-0.00001")), "f"), "0.0000")

    def test_exact_paid_beta_numeric_boundaries_are_enforced(self):
        maximum_sell = sell_scenario_payload(
            self.opportunity.pk,
            name="Maximum Sell Inputs",
        )
        maximum_sell.update(
            {
                "number_of_units": 100_000,
                "land_cost": "10000000000.00",
                "hard_cost_per_unit": "10000000000.00",
                "infrastructure_cost": "10000000000.00",
                "soft_cost_percentage": "100.0000",
                "other_project_costs": "10000000000.00",
                "sale_price_per_unit": "10000000000.00",
                "selling_cost_percentage": "100.0000",
            }
        )
        accepted = self.create_scenario(maximum_sell)
        self.assertEqual(
            accepted.status_code,
            status.HTTP_201_CREATED,
            accepted.data,
        )

        minimum_and_maximum_rent = rent_scenario_payload(
            self.opportunity.pk,
            name="Rent Boundary Inputs",
        )
        minimum_and_maximum_rent.update(
            {
                "number_of_units": 1,
                "land_cost": "0.00",
                "hard_cost_per_unit": "0.00",
                "infrastructure_cost": "0.00",
                "soft_cost_percentage": "0.0000",
                "other_project_costs": "0.00",
                "monthly_rent_per_unit": "10000000000.00",
                "vacancy_rate": "100.0000",
                "operating_expense_percentage": "100.0000",
                "cap_rate": "0.0001",
                "loan_amount": "10000000000.00",
                "interest_rate": "50.0000",
                "amortization_months": 1,
            }
        )
        accepted = self.create_scenario(minimum_and_maximum_rent)
        self.assertEqual(
            accepted.status_code,
            status.HTTP_201_CREATED,
            accepted.data,
        )

        rejected_inputs = [
            ("number_of_units", 100_001, "rent"),
            ("land_cost", "10000000000.01", "rent"),
            ("hard_cost_per_unit", "10000000000.01", "rent"),
            ("infrastructure_cost", "10000000000.01", "rent"),
            ("other_project_costs", "10000000000.01", "rent"),
            ("monthly_rent_per_unit", "10000000000.01", "rent"),
            ("loan_amount", "10000000000.01", "rent"),
            ("sale_price_per_unit", "10000000000.01", "sell"),
            ("soft_cost_percentage", "100.0001", "rent"),
            ("vacancy_rate", "100.0001", "rent"),
            ("operating_expense_percentage", "100.0001", "rent"),
            ("selling_cost_percentage", "100.0001", "sell"),
            ("interest_rate", "50.0001", "rent"),
            ("cap_rate", "50.0001", "rent"),
            ("cap_rate", "0.0000", "rent"),
            ("amortization_months", 601, "rent"),
            ("amortization_months", 0, "rent"),
        ]
        for field, value, strategy in rejected_inputs:
            with self.subTest(field=field, value=value):
                payload = (
                    rent_scenario_payload(self.opportunity.pk)
                    if strategy == "rent"
                    else sell_scenario_payload(self.opportunity.pk)
                )
                payload[field] = value
                rejected = self.create_scenario(payload)
                self.assertEqual(
                    rejected.status_code,
                    status.HTTP_400_BAD_REQUEST,
                    rejected.data,
                )
                self.assertIn(field, rejected.data)

        maximum_rent = rent_scenario_payload(
            self.opportunity.pk,
            name="Maximum Rent Rate and Term",
        )
        maximum_rent.update(
            {
                "cap_rate": "50.0000",
                "interest_rate": "50.0000",
                "amortization_months": 600,
            }
        )
        accepted = self.create_scenario(maximum_rent)
        self.assertEqual(
            accepted.status_code,
            status.HTTP_201_CREATED,
            accepted.data,
        )

    def test_owner_direct_approval_and_stage_advance_are_separate(self):
        selected = self.create_and_select()
        scenario_id = selected.data["id"]
        self.assertTrue(selected.data["is_selected"])
        self.assertEqual(
            selected.data["allowed_actions"],
            ["edit", "duplicate", "approve"],
        )
        calculation_hash = selected.data["calculation_hash"]
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.current_stage, 5)

        missing_confirmation = self.scenario_action(
            scenario_id,
            "approve",
            {"comment": "", "confirm_self_approval": False},
        )
        self.assertEqual(
            missing_confirmation.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        approved = self.scenario_action(
            scenario_id,
            "approve",
            {
                "comment": "Confirmed current assumptions.",
                "confirm_self_approval": True,
            },
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        self.assertEqual(approved.data["status"], "approved")
        self.assertEqual(approved.data["calculation_hash"], calculation_hash)
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.current_stage, 5)

        approval = Approval.objects.get(
            stage_record__sequence=5,
            financial_scenario_id=scenario_id,
        )
        self.assertEqual(approval.status, Approval.Status.APPROVED)
        self.assertTrue(approval.direct_owner_decision)
        self.assertTrue(approval.material_snapshot)
        advanced = self.advance_stage(self.opportunity, 5)
        self.assertEqual(advanced.status_code, status.HTTP_200_OK, advanced.data)
        transition = StageTransition.objects.get(
            opportunity=self.opportunity,
            from_stage__sequence=5,
        )
        self.assertEqual(transition.approval, approval)

    def test_generic_finance_approval_endpoints_cannot_bypass_scenario(self):
        selected = self.create_and_select()
        scenario_id = selected.data["id"]
        self.client.force_authenticate(self.team_user)
        submitted = self.scenario_action(scenario_id, "submit")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(self.owner)

        generic_submit = self.submit_stage(self.opportunity, 5)
        self.assertEqual(
            generic_submit.status_code,
            status.HTTP_409_CONFLICT,
            generic_submit.data,
        )
        self.assertEqual(
            generic_submit.data["code"],
            "financial_scenario_required",
        )
        generic_approve = self.approve_stage(self.opportunity, 5)
        self.assertEqual(
            generic_approve.status_code,
            status.HTTP_409_CONFLICT,
            generic_approve.data,
        )
        generic_reject = self.client.post(
            reverse(
                "opportunity-reject-approval",
                args=[self.opportunity.pk, 5],
            ),
            {"comment": "Attempted generic decision."},
            format="json",
        )
        self.assertEqual(
            generic_reject.status_code,
            status.HTTP_409_CONFLICT,
            generic_reject.data,
        )
        scenario = FinancialScenario.objects.get(pk=scenario_id)
        approval = Approval.objects.get(financial_scenario=scenario)
        self.assertEqual(scenario.status, FinancialScenario.Status.SUBMITTED)
        self.assertEqual(approval.status, Approval.Status.REQUESTED)

    def test_unlinked_legacy_finance_approval_does_not_expose_advance(self):
        created = self.create_scenario()
        scenario = FinancialScenario.objects.get(pk=created.data["id"])
        stage = self.opportunity.stages.get(sequence=5)
        approval = Approval.objects.create(
            organization=self.organization,
            opportunity=self.opportunity,
            stage_record=stage,
            financial_scenario=scenario,
            attempt=1,
            material_digest="c" * 64,
            requested_by=self.owner,
        )
        approval.status = Approval.Status.APPROVED
        approval.decided_by = self.owner
        approval.decided_at = timezone.now()
        approval.self_approval_confirmed = True
        approval.save()

        detail = self.client.get(
            reverse("opportunity-detail", args=[self.opportunity.pk])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        finance_stage = detail.data["stages"][4]
        self.assertEqual(finance_stage["approval_state"], "editing")
        self.assertEqual(finance_stage["allowed_actions"], ["edit"])
        blocked = self.advance_stage(self.opportunity, 5)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_required")

    def test_team_member_can_create_select_submit_but_cannot_decide(self):
        self.client.force_authenticate(self.team_user)
        selected = self.create_and_select(
            rent_scenario_payload(self.opportunity.pk, name="Team Projection")
        )
        submitted = self.scenario_action(selected.data["id"], "submit")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)
        forbidden = self.scenario_action(
            selected.data["id"],
            "approve",
            {"comment": "", "confirm_self_approval": False},
        )
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)
        forbidden = self.scenario_action(
            selected.data["id"],
            "reject",
            {"comment": "Team cannot decide."},
        )
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.owner)
        approved = self.scenario_action(
            selected.data["id"],
            "approve",
            {"comment": "", "confirm_self_approval": False},
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        approval = Approval.objects.get(financial_scenario_id=selected.data["id"])
        self.assertFalse(approval.self_approval_confirmed)

    def test_viewer_is_read_only(self):
        created = self.create_scenario()
        viewer = verified_user("finance-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=viewer,
            role=Membership.Role.VIEWER,
        )
        self.client.force_authenticate(viewer)
        detail = self.client.get(
            reverse("financial-scenario-detail", args=[created.data["id"]])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["allowed_actions"], [])
        create = self.create_scenario(
            rent_scenario_payload(
                self.opportunity.pk,
                name="Viewer Attempt",
            )
        )
        self.assertEqual(create.status_code, status.HTTP_403_FORBIDDEN)
        patch = self.client.patch(
            reverse("financial-scenario-detail", args=[created.data["id"]]),
            {"name": "Viewer Rewrite"},
            format="json",
        )
        self.assertEqual(patch.status_code, status.HTTP_403_FORBIDDEN)
        selected = self.scenario_action(created.data["id"], "select")
        self.assertEqual(selected.status_code, status.HTTP_403_FORBIDDEN)

    def test_rejection_requires_comment_then_edit_and_resubmit(self):
        selected = self.create_and_select()
        scenario_id = selected.data["id"]
        self.client.force_authenticate(self.team_user)
        self.scenario_action(scenario_id, "submit")
        self.client.force_authenticate(self.owner)
        missing = self.scenario_action(
            scenario_id,
            "reject",
            {"comment": "   "},
        )
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        rejected = self.scenario_action(
            scenario_id,
            "reject",
            {"comment": "Increase rent evidence quality."},
        )
        self.assertEqual(rejected.status_code, status.HTTP_200_OK, rejected.data)
        self.assertEqual(rejected.data["status"], "rejected")
        self.assertEqual(
            rejected.data["decision_comment"],
            "Increase rent evidence quality.",
        )
        edited = self.client.patch(
            reverse("financial-scenario-detail", args=[scenario_id]),
            {"monthly_rent_per_unit": "3100.00"},
            format="json",
        )
        self.assertEqual(edited.status_code, status.HTTP_200_OK, edited.data)
        self.assertEqual(edited.data["status"], "draft")
        self.client.force_authenticate(self.team_user)
        resubmitted = self.scenario_action(scenario_id, "submit")
        self.assertEqual(resubmitted.status_code, status.HTTP_200_OK)
        approvals = Approval.objects.filter(financial_scenario_id=scenario_id)
        self.assertEqual(approvals.count(), 2)
        self.assertEqual(approvals.order_by("-attempt").first().attempt, 2)

    def test_approved_immutable_revision_and_duplicate_version_rules(self):
        selected = self.create_and_select()
        scenario_id = selected.data["id"]
        approved = self.submit_and_approve(scenario_id)
        original = FinancialScenario.objects.get(pk=scenario_id)

        patch = self.client.patch(
            reverse("financial-scenario-detail", args=[scenario_id]),
            {"monthly_rent_per_unit": "9999.00"},
            format="json",
        )
        self.assertEqual(patch.status_code, status.HTTP_400_BAD_REQUEST)
        original.name = "Attempted model rewrite"
        with self.assertRaises(DjangoValidationError):
            original.save()
        with self.assertRaises(DjangoValidationError):
            FinancialScenario.objects.filter(pk=original.pk).update(
                name="Bulk rewrite"
            )
        with self.assertRaises(DjangoValidationError):
            FinancialScenario.objects.filter(pk=original.pk).delete()
        with self.assertRaises(DjangoValidationError):
            original.delete()

        revision = self.scenario_action(
            scenario_id,
            "revise",
            {"name": "Approved Underwriting Revision"},
        )
        self.assertEqual(revision.status_code, status.HTTP_201_CREATED, revision.data)
        self.assertEqual(revision.data["version"], 2)
        self.assertEqual(revision.data["lineage_id"], approved.data["lineage_id"])
        self.assertEqual(str(revision.data["revised_from"]), scenario_id)
        self.assertEqual(revision.data["status"], "draft")
        self.assertFalse(revision.data["is_selected"])

        duplicate = self.scenario_action(
            scenario_id,
            "duplicate",
            {"name": "Independent Alternative"},
        )
        self.assertEqual(
            duplicate.status_code,
            status.HTTP_201_CREATED,
            duplicate.data,
        )
        self.assertEqual(duplicate.data["version"], 1)
        self.assertNotEqual(
            duplicate.data["lineage_id"],
            approved.data["lineage_id"],
        )
        self.assertIsNone(duplicate.data["revised_from"])

    def test_selecting_new_draft_stales_approved_finance_gate(self):
        first = self.create_and_select()
        self.submit_and_approve(first.data["id"])
        approval = Approval.objects.get(financial_scenario_id=first.data["id"])
        second = self.create_scenario(
            sell_scenario_payload(
                self.opportunity.pk,
                name="Alternative Sell",
            )
        )
        selected = self.scenario_action(second.data["id"], "select")
        self.assertEqual(selected.status_code, status.HTTP_200_OK, selected.data)
        approval.refresh_from_db()
        self.assertEqual(approval.effective_state, "stale")
        self.opportunity.refresh_from_db()
        self.assertEqual(
            str(self.opportunity.selected_financial_scenario_id),
            second.data["id"],
        )
        blocked = self.advance_stage(self.opportunity, 5)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_required")
        stale_event = AuditEvent.objects.get(
            event_type="approval.stale",
            object_id=str(approval.pk),
        )
        self.assertEqual(
            stale_event.metadata["changed_fields"],
            ["financial_scenario.selection"],
        )

    def test_revision_after_completed_finance_resets_and_audits_workflow(self):
        historical = self.create_and_select()
        self.submit_and_approve(historical.data["id"])

        effective = self.create_scenario(
            sell_scenario_payload(
                self.opportunity.pk,
                name="Effective Finance Scenario",
            )
        )
        self.assertEqual(
            effective.status_code,
            status.HTTP_201_CREATED,
            effective.data,
        )
        selected = self.scenario_action(effective.data["id"], "select")
        self.assertEqual(selected.status_code, status.HTTP_200_OK, selected.data)
        self.submit_and_approve(effective.data["id"])

        response = self.advance_stage(self.opportunity, 5)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        completed_at = timezone.now()
        self.opportunity.stages.filter(sequence__gte=6).update(
            status=StageRecord.Status.COMPLETED,
            reached_at=completed_at,
            completed_at=completed_at,
        )
        self.opportunity.status = Opportunity.Status.COMPLETED
        self.opportunity.current_stage = 9
        self.opportunity.save(
            update_fields=["status", "current_stage", "updated_at"],
        )

        self.opportunity.refresh_from_db()
        self.assertEqual(
            self.opportunity.status,
            Opportunity.Status.COMPLETED,
        )
        stages_before = {
            stage.sequence: {
                "id": stage.pk,
                "status": stage.status,
                "reached_at": stage.reached_at,
                "completed_at": stage.completed_at,
            }
            for stage in self.opportunity.stages.all()
        }
        transition_ids = set(
            self.opportunity.transitions.values_list("id", flat=True)
        )
        scenario_ids = set(
            self.opportunity.financial_scenarios.values_list("id", flat=True)
        )

        historical_revision = self.scenario_action(
            historical.data["id"],
            "revise",
            {"name": "Historical Revision Attempt"},
        )
        self.assertEqual(
            historical_revision.status_code,
            status.HTTP_409_CONFLICT,
            historical_revision.data,
        )
        self.assertEqual(
            historical_revision.data["code"],
            "finance_scenario_not_effective",
        )
        self.opportunity.refresh_from_db()
        self.assertEqual(
            self.opportunity.status,
            Opportunity.Status.COMPLETED,
        )

        revision = self.scenario_action(
            effective.data["id"],
            "revise",
            {"name": "Effective Finance Revision"},
        )
        self.assertEqual(
            revision.status_code,
            status.HTTP_201_CREATED,
            revision.data,
        )
        self.assertEqual(revision.data["version"], 2)
        self.assertEqual(revision.data["status"], "draft")
        self.assertFalse(revision.data["is_selected"])

        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.status, Opportunity.Status.ACTIVE)
        self.assertEqual(self.opportunity.current_stage, 5)
        self.assertIsNone(self.opportunity.selected_financial_scenario_id)
        stages_after = {
            stage.sequence: stage
            for stage in self.opportunity.stages.all()
        }
        self.assertEqual(
            {sequence: stage.pk for sequence, stage in stages_after.items()},
            {
                sequence: snapshot["id"]
                for sequence, snapshot in stages_before.items()
            },
        )
        for sequence in (1, 2, 3, 4):
            self.assertEqual(
                stages_after[sequence].status,
                StageRecord.Status.COMPLETED,
            )
            self.assertEqual(
                stages_after[sequence].completed_at,
                stages_before[sequence]["completed_at"],
            )
        self.assertEqual(
            stages_after[5].status,
            StageRecord.Status.CURRENT,
        )
        self.assertEqual(
            stages_after[5].reached_at,
            stages_before[5]["reached_at"],
        )
        self.assertIsNone(stages_after[5].completed_at)
        for sequence in (6, 7, 8, 9):
            self.assertEqual(
                stages_after[sequence].status,
                StageRecord.Status.LOCKED,
            )
            self.assertIsNone(stages_after[sequence].reached_at)
            self.assertIsNone(stages_after[sequence].completed_at)

        self.assertEqual(
            set(self.opportunity.transitions.values_list("id", flat=True)),
            transition_ids,
        )
        self.assertEqual(
            set(
                self.opportunity.financial_scenarios.exclude(
                    pk=revision.data["id"],
                ).values_list("id", flat=True)
            ),
            scenario_ids,
        )
        approval = Approval.objects.filter(
            opportunity=self.opportunity,
            stage_record__sequence=5,
            status=Approval.Status.APPROVED,
            stale_at__isnull=False,
        ).order_by("-attempt").first()
        self.assertIsNotNone(approval)
        self.assertEqual(approval.staled_by, self.owner)
        self.assertIn(
            "revised after Capital Stack & Financing completion",
            approval.stale_reason,
        )

        reset_event = AuditEvent.objects.get(
            event_type="opportunity.finance_reset",
            object_id=str(self.opportunity.pk),
        )
        self.assertEqual(
            reset_event.metadata["source_scenario_id"],
            effective.data["id"],
        )
        self.assertEqual(
            reset_event.metadata["revision_scenario_id"],
            revision.data["id"],
        )
        self.assertEqual(
            reset_event.metadata["prior_workflow"]["opportunity_status"],
            Opportunity.Status.COMPLETED,
        )
        self.assertEqual(
            reset_event.metadata["prior_workflow"]["current_stage"],
            9,
        )
        self.assertEqual(
            reset_event.metadata["reset_workflow"]["relocked_stages"],
            [6, 7, 8, 9],
        )
        self.assertEqual(
            len(reset_event.metadata["staled_approval_ids"]),
            1,
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                event_type="financial_scenario.revised",
                object_id=revision.data["id"],
            ).exists()
        )
        blocked = self.advance_stage(self.opportunity, 5)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_required")

        selected_revision = self.scenario_action(
            revision.data["id"],
            "select",
        )
        self.assertEqual(
            selected_revision.status_code,
            status.HTTP_200_OK,
            selected_revision.data,
        )
        blocked = self.advance_stage(self.opportunity, 5)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_required")

        self.submit_and_approve(revision.data["id"])
        readvanced = self.advance_stage(self.opportunity, 5)
        self.assertEqual(
            readvanced.status_code,
            status.HTTP_200_OK,
            readvanced.data,
        )
        self.assertEqual(
            self.opportunity.transitions.filter(
                from_stage__sequence=5,
            ).count(),
            2,
        )

    def test_pending_decision_blocks_selecting_another_scenario(self):
        first = self.create_and_select()
        self.client.force_authenticate(self.team_user)
        self.scenario_action(first.data["id"], "submit")
        self.client.force_authenticate(self.owner)
        second = self.create_scenario(
            sell_scenario_payload(self.opportunity.pk, name="Pending Alternative")
        )
        blocked = self.scenario_action(second.data["id"], "select")
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_requested")

    def test_material_edit_reopens_stale_submitted_scenario_for_resubmission(self):
        selected = self.create_and_select()
        scenario_id = selected.data["id"]
        self.client.force_authenticate(self.team_user)
        submitted = self.scenario_action(scenario_id, "submit")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(self.owner)
        changed = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {"description": "Updated underwriting basis."},
            format="json",
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK, changed.data)
        scenario = FinancialScenario.objects.get(pk=scenario_id)
        self.assertEqual(scenario.status, FinancialScenario.Status.DRAFT)
        first_approval = scenario.stage_approvals.get(attempt=1)
        self.assertEqual(first_approval.effective_state, "stale")
        self.assertTrue(
            AuditEvent.objects.filter(
                event_type="financial_scenario.reopened",
                object_id=str(scenario.pk),
            ).exists()
        )
        self.client.force_authenticate(self.team_user)
        resubmitted = self.scenario_action(scenario_id, "submit")
        self.assertEqual(
            resubmitted.status_code,
            status.HTTP_200_OK,
            resubmitted.data,
        )
        self.assertEqual(
            scenario.stage_approvals.order_by("-attempt").first().attempt,
            2,
        )

    def test_cross_workspace_list_detail_actions_and_creation_are_isolated(self):
        own = self.create_scenario()
        other_owner = verified_user("other-finance-owner@example.com")
        other_organization = workspace_for(
            other_owner,
            "Other Financial Workspace",
        )
        self.client.force_authenticate(other_owner)
        other_opportunity = self.create_opportunity(name="Other Finance")
        self.advance_to_finance(other_opportunity, actor=other_owner)
        foreign = self.create_scenario(
            rent_scenario_payload(other_opportunity.pk, name="Foreign Scenario"),
            opportunity=other_opportunity,
        )
        self.assertEqual(foreign.status_code, status.HTTP_201_CREATED, foreign.data)

        self.client.force_authenticate(self.owner)
        listing = self.client.get(reverse("financial-scenario-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {item["id"] for item in listing.data},
            {own.data["id"]},
        )
        detail = self.client.get(
            reverse("financial-scenario-detail", args=[foreign.data["id"]])
        )
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)
        action = self.scenario_action(foreign.data["id"], "select")
        self.assertEqual(action.status_code, status.HTTP_404_NOT_FOUND)
        create = self.create_scenario(
            rent_scenario_payload(other_opportunity.pk, name="Cross Tenant")
        )
        self.assertEqual(create.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(other_opportunity.organization, other_organization)

    def test_scenario_links_defensively_reject_other_opportunities(self):
        scenario_response = self.create_scenario()
        scenario = FinancialScenario.objects.get(pk=scenario_response.data["id"])
        other = self.create_opportunity(name="Same Tenant Other Deal")
        self.advance_to_finance(other)

        other.selected_financial_scenario = scenario
        with self.assertRaises(DjangoValidationError):
            other.save()
        other_stage = other.stages.get(sequence=5)
        with self.assertRaises(DjangoValidationError):
            Approval.objects.create(
                organization=self.organization,
                opportunity=other,
                stage_record=other_stage,
                financial_scenario=scenario,
                attempt=1,
                material_digest="a" * 64,
                requested_by=self.owner,
            )
        nonfinance_stage = self.opportunity.stages.get(sequence=3)
        with self.assertRaises(DjangoValidationError):
            Approval.objects.create(
                organization=self.organization,
                opportunity=self.opportunity,
                stage_record=nonfinance_stage,
                financial_scenario=scenario,
                attempt=1,
                material_digest="b" * 64,
                requested_by=self.owner,
            )

        Opportunity.objects.filter(pk=other.pk).update(
            selected_financial_scenario=scenario
        )
        corrupted = self.advance_stage(other, 5)
        self.assertEqual(corrupted.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            corrupted.data["code"],
            "financial_scenario_mismatch",
        )

    def test_non_revision_mutations_are_blocked_after_finance_completion(self):
        future = self.create_opportunity(name="Future Finance")
        early_create = self.create_scenario(
            rent_scenario_payload(future.pk, name="Too Early"),
            opportunity=future,
        )
        self.assertEqual(
            early_create.status_code,
            status.HTTP_409_CONFLICT,
            early_create.data,
        )
        self.assertEqual(
            early_create.data["code"],
            "finance_stage_not_current",
        )

        selected = self.create_and_select()
        self.submit_and_approve(selected.data["id"])
        advanced = self.advance_stage(self.opportunity, 5)
        self.assertEqual(advanced.status_code, status.HTTP_200_OK)
        for action in ("duplicate", "select"):
            with self.subTest(action=action):
                response = self.scenario_action(selected.data["id"], action)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_409_CONFLICT,
                    response.data,
                )
                self.assertEqual(
                    response.data["code"],
                    "finance_stage_not_current",
                )
        late_create = self.create_scenario(
            rent_scenario_payload(
                self.opportunity.pk,
                name="Too Late",
            )
        )
        self.assertEqual(late_create.status_code, status.HTTP_409_CONFLICT)

    def test_audit_events_and_admin_protection_cover_financial_lifecycle(self):
        created = self.create_scenario()
        scenario_id = created.data["id"]
        self.client.patch(
            reverse("financial-scenario-detail", args=[scenario_id]),
            {"monthly_rent_per_unit": "3050.00"},
            format="json",
        )
        self.scenario_action(scenario_id, "select")
        self.client.force_authenticate(self.team_user)
        self.scenario_action(scenario_id, "submit")
        self.client.force_authenticate(self.owner)
        self.scenario_action(
            scenario_id,
            "reject",
            {"comment": "Revise the assumptions."},
        )
        event_types = set(
            AuditEvent.objects.filter(
                object_id=str(scenario_id),
            ).values_list("event_type", flat=True)
        )
        self.assertTrue(
            {
                "financial_scenario.created",
                "financial_scenario.updated",
                "financial_scenario.selected",
                "financial_scenario.submitted",
                "financial_scenario.rejected",
            }.issubset(event_types)
        )
        model_admin = site._registry[FinancialScenario]
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
        self.assertFalse(model_admin.has_delete_permission(None))
        self.assertEqual(
            set(model_admin.get_readonly_fields(None)),
            {field.name for field in FinancialScenario._meta.fields},
        )
