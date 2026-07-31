import uuid
from datetime import date

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    Acquisition,
    AcquisitionChecklistItem,
    AcquisitionGateApproval,
    AuditEvent,
    Comment,
    Document,
    Job,
    Membership,
    Notification,
    Opportunity,
    StageRecord,
    Task,
)

from .helpers import (
    parcel_payload,
    rent_scenario_payload,
    verified_user,
    workspace_for,
)


class AcquisitionWorkspaceApiTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("acquisition-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Acquisition Test Workspace",
        )
        self.team_user = verified_user("acquisition-team@example.com")
        self.team_membership = Membership.objects.create(
            organization=self.organization,
            user=self.team_user,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("acquisition-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.client.force_authenticate(self.owner)
        created = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(name="Canyon Crossing"),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.opportunity = Opportunity.objects.get(pk=created.data["id"])
        self._make_stage_three_current(self.opportunity)
        response = self.client.post(
            reverse("acquisition-list"),
            {"opportunity": str(self.opportunity.pk)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.acquisition = Acquisition.objects.get(pk=response.data["id"])

    def _make_stage_three_current(self, opportunity):
        opportunity.stages.filter(sequence__lt=3).update(
            status=StageRecord.Status.COMPLETED,
            completed_at=timezone.now(),
        )
        opportunity.stages.filter(sequence=3).update(
            status=StageRecord.Status.CURRENT,
            reached_at=timezone.now(),
        )
        opportunity.current_stage = 3
        opportunity.save(update_fields=["current_stage", "updated_at"])

    def _detail(self):
        return self.client.get(
            reverse("acquisition-detail", args=[self.acquisition.pk])
        )

    def _patch(self, payload):
        return self.client.patch(
            reverse("acquisition-detail", args=[self.acquisition.pk]),
            payload,
            format="json",
        )

    def _gate(self, gate, action, payload=None):
        return self.client.post(
            reverse(
                f"acquisition-{action}-gate",
                args=[self.acquisition.pk, gate],
            ),
            payload or {},
            format="json",
        )

    def _approve_gate(self, gate):
        return self._gate(
            gate,
            "approve",
            {"confirm_self_approval": True},
        )

    def _approve_offer_and_agreement(self):
        response = self._patch(
            {
                "status": "loi_drafted",
                "initial_offer_amount": "1375000.00",
                "loi_date": "2026-08-01",
                "financing_contingency": True,
                "inspection_contingency": True,
            }
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        approved = self._approve_gate("offer")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        offered = self._patch({"status": "offer_submitted"})
        self.assertEqual(offered.status_code, status.HTTP_200_OK, offered.data)
        agreement_data = self._patch(
            {
                "status": "negotiating",
                "accepted_purchase_price": "1400000.00",
                "earnest_money_deposit": "50000.00",
                "option_extension_fees": "10000.00",
                "contract_execution_date": "2026-08-05",
                "earnest_money_due_date": "2026-08-08",
                "due_diligence_deadline": "2026-09-05",
                "financing_deadline": "2026-09-20",
                "entitlement_deadline": "2026-09-25",
                "scheduled_closing_date": "2026-10-01",
                "entitlement_contingency": True,
            }
        )
        self.assertEqual(
            agreement_data.status_code,
            status.HTTP_200_OK,
            agreement_data.data,
        )
        approved = self._approve_gate("purchase_agreement")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        contracted = self._patch({"status": "under_contract"})
        self.assertEqual(
            contracted.status_code,
            status.HTTP_200_OK,
            contracted.data,
        )

    def test_creation_seeds_workspace_and_is_idempotent(self):
        response = self._detail()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "evaluating")
        self.assertEqual(len(response.data["checklist"]), 10)
        self.assertEqual(
            {item["item_type"] for item in response.data["checklist"]},
            set(AcquisitionChecklistItem.ItemType.values),
        )
        self.assertEqual(
            {gate["gate"] for gate in response.data["gates"]},
            set(AcquisitionGateApproval.Gate.values),
        )
        self.assertEqual(
            response.data["internal_owner"]["id"]
            if response.data["internal_owner"]
            else None,
            str(self.opportunity.owner_id)
            if self.opportunity.owner_id
            else None,
        )
        duplicate = self.client.post(
            reverse("acquisition-list"),
            {"opportunity": str(self.opportunity.pk)},
            format="json",
        )
        self.assertEqual(duplicate.status_code, status.HTTP_200_OK)
        self.assertEqual(Acquisition.objects.count(), 1)
        self.assertTrue(
            AuditEvent.objects.filter(
                event_type="acquisition.created",
                metadata__opportunity_id=str(self.opportunity.pk),
            ).exists()
        )

    def test_terms_dates_contacts_and_deadline_validation(self):
        invalid = self._patch(
            {
                "loi_date": "2026-08-10",
                "contract_execution_date": "2026-08-05",
            }
        )
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("contract_execution_date", invalid.data)

        edited = self._patch(
            {
                "initial_offer_amount": "1350000.00",
                "earnest_money_deposit": "45000.00",
                "financing_contingency": True,
                "inspection_contingency": True,
                "notes": "Confirm seller authority before execution.",
                "special_terms": "Thirty-day diligence extension option.",
                "loi_date": "2026-08-01",
                "contract_execution_date": "2026-08-05",
                "due_diligence_deadline": "2026-09-05",
                "scheduled_closing_date": "2026-10-01",
            }
        )
        self.assertEqual(edited.status_code, status.HTTP_200_OK, edited.data)
        self.assertEqual(edited.data["initial_offer_amount"], "1350000.00")
        contact = self.client.patch(
            reverse(
                "acquisition-contact",
                args=[self.acquisition.pk, "seller"],
            ),
            {
                "name": "Jordan Seller",
                "company": "Canyon Holdings",
                "email": "seller@example.com",
                "phone": "512-555-0132",
                "notes": "Entity authority pending.",
            },
            format="json",
        )
        self.assertEqual(contact.status_code, status.HTTP_201_CREATED, contact.data)
        seller = next(
            item for item in contact.data["contacts"] if item["role"] == "seller"
        )
        self.assertEqual(seller["company"], "Canyon Holdings")
        self.assertEqual(
            contact.data["critical_deadlines"][0]["field"],
            "due_diligence_deadline",
        )

    def test_checklist_completion_records_actor_and_stales_closing_gate(self):
        item = self.client.patch(
            reverse(
                "acquisition-checklist",
                args=[self.acquisition.pk, "title_report"],
            ),
            {"status": "complete", "notes": "No material exception found."},
            format="json",
        )
        self.assertEqual(item.status_code, status.HTTP_200_OK, item.data)
        title = next(
            row
            for row in item.data["checklist"]
            if row["item_type"] == "title_report"
        )
        self.assertEqual(title["status"], "complete")
        self.assertEqual(title["completed_by_email"], self.owner.email)
        self.assertIsNotNone(title["completed_at"])

    def test_material_deal_edit_stales_offer_gate(self):
        prepared = self._patch(
            {
                "status": "loi_drafted",
                "initial_offer_amount": "1300000.00",
            }
        )
        self.assertEqual(prepared.status_code, status.HTTP_200_OK)
        approved = self._gate(
            "offer",
            "approve",
            {
                "comment": "Within the acquisition authority range.",
                "confirm_self_approval": True,
            },
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        gate = next(
            item for item in approved.data["gates"] if item["gate"] == "offer"
        )
        self.assertEqual(
            gate["approval"]["request_comment"],
            "Within the acquisition authority range.",
        )
        revised = self._patch({"initial_offer_amount": "1325000.00"})
        self.assertEqual(revised.status_code, status.HTTP_200_OK, revised.data)
        gate = next(
            item for item in revised.data["gates"] if item["gate"] == "offer"
        )
        self.assertEqual(gate["state"], "stale")
        blocked = self._patch({"status": "offer_submitted"})
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "offer_approval_required")

    def test_offer_agreement_closing_gates_and_acquired_advancement(self):
        self._approve_offer_and_agreement()
        due_diligence = self._patch({"status": "due_diligence"})
        self.assertEqual(
            due_diligence.status_code,
            status.HTTP_200_OK,
            due_diligence.data,
        )
        for item_type in AcquisitionChecklistItem.ItemType.values:
            completed = self.client.patch(
                reverse(
                    "acquisition-checklist",
                    args=[self.acquisition.pk, item_type],
                ),
                {"status": "complete", "notes": "Reviewed."},
                format="json",
            )
            self.assertEqual(
                completed.status_code,
                status.HTTP_200_OK,
                completed.data,
            )
        scheduled = self._patch({"status": "closing_scheduled"})
        self.assertEqual(scheduled.status_code, status.HTTP_200_OK, scheduled.data)
        approved = self._approve_gate("closing")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        acquired = self._patch(
            {
                "actual_closing_date": "2026-10-01",
                "status": "acquired",
            }
        )
        self.assertEqual(acquired.status_code, status.HTTP_200_OK, acquired.data)
        self.assertIn("advance", acquired.data["allowed_actions"])
        advanced = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 3},
            format="json",
        )
        self.assertEqual(advanced.status_code, status.HTTP_200_OK, advanced.data)
        self.assertEqual(advanced.data["current_stage"], 4)
        transition = self.opportunity.transitions.get(from_stage__sequence=3)
        self.assertEqual(
            transition.metadata["advancement_basis"],
            "property_acquired",
        )

    def test_termination_requires_reason_and_is_owner_decided(self):
        missing_reason = self._gate(
            "termination",
            "approve",
            {"confirm_self_approval": True},
        )
        self.assertEqual(
            missing_reason.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        approved = self._gate(
            "termination",
            "approve",
            {
                "comment": "Seller would not cure the title exception.",
                "confirm_self_approval": True,
            },
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        self.assertEqual(approved.data["status"], "terminated")
        blocked = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 3},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            blocked.data["code"],
            "acquisition_not_ready_for_entitlements",
        )

    def test_preclosing_finance_policy_does_not_skip_acquisition(self):
        blocked = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 3},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            blocked.data["code"],
            "acquisition_not_ready_for_entitlements",
        )
        self.client.force_authenticate(self.team_user)
        forbidden = self.client.post(
            reverse(
                "acquisition-preclosing-finance-policy",
                args=[self.acquisition.pk],
            ),
            {"enabled": True},
            format="json",
        )
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.owner)
        enabled = self.client.post(
            reverse(
                "acquisition-preclosing-finance-policy",
                args=[self.acquisition.pk],
            ),
            {"enabled": True},
            format="json",
        )
        self.assertEqual(enabled.status_code, status.HTTP_200_OK, enabled.data)
        self.assertTrue(enabled.data["preclosing_finance_policy"]["enabled"])
        opportunity_detail = self.client.get(
            reverse("opportunity-detail", args=[self.opportunity.pk])
        )
        finance_stage = next(
            stage
            for stage in opportunity_detail.data["stages"]
            if stage["sequence"] == 5
        )
        self.assertTrue(finance_stage["early_access"])
        self.assertEqual(finance_stage["allowed_actions"], ["edit"])
        overlapping_scenario = self.client.post(
            reverse("financial-scenario-list"),
            rent_scenario_payload(
                self.opportunity.pk,
                name="Pre-closing financing work",
            ),
            format="json",
        )
        self.assertEqual(
            overlapping_scenario.status_code,
            status.HTTP_201_CREATED,
            overlapping_scenario.data,
        )
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.current_stage, 3)
        still_blocked = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 3},
            format="json",
        )
        self.assertEqual(
            still_blocked.status_code,
            status.HTTP_409_CONFLICT,
            still_blocked.data,
        )
        self.assertEqual(
            still_blocked.data["code"],
            "acquisition_not_ready_for_entitlements",
        )

    def test_documents_tasks_comments_and_activity_are_connected(self):
        stage = self.acquisition.stage_record
        document_id = uuid.uuid4()
        scan_job = Job.objects.create(
            organization=self.organization,
            job_type=Job.Type.MALWARE_SCANNING,
            created_by=self.owner,
            idempotency_key=f"acquisition-document-{document_id}",
            request_fingerprint="b" * 64,
            related_resource_type="document",
            related_resource_id=str(document_id),
        )
        Document.objects.create(
            id=document_id,
            organization=self.organization,
            opportunity=self.opportunity,
            stage_record=stage,
            original_filename="title-report.pdf",
            extension=".pdf",
            reported_content_type="application/pdf",
            detected_content_type="application/pdf",
            size_bytes=200,
            sha256="a" * 64,
            storage_key=f"tests/{uuid.uuid4()}/title-report.pdf",
            scan_status=Document.ScanStatus.PENDING,
            scan_job=scan_job,
            created_by=self.owner,
        )
        task = Task.objects.create(
            organization=self.organization,
            opportunity=self.opportunity,
            stage_record=stage,
            title="Resolve title exception",
            created_by=self.owner,
        )
        Comment.objects.create(
            organization=self.organization,
            task=task,
            body="Counsel is reviewing the exception.",
            author=self.owner,
        )
        response = self._detail()
        self.assertEqual(
            response.data["connected_records"],
            {
                "documents": 1,
                "tasks": 1,
                "open_tasks": 1,
                "comments": 1,
            },
        )
        self.assertTrue(response.data["recent_activity"])

    def test_viewer_and_cross_tenant_access_are_isolated(self):
        self.client.force_authenticate(self.viewer)
        visible = self._detail()
        self.assertEqual(visible.status_code, status.HTTP_200_OK)
        self.assertEqual(visible.data["allowed_actions"], [])
        forbidden = self._patch({"notes": "Viewer edit"})
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

        foreign_owner = verified_user("foreign-acquisition@example.com")
        workspace_for(foreign_owner, "Foreign Workspace")
        self.client.force_authenticate(foreign_owner)
        hidden = self._detail()
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)
        hidden_list = self.client.get(
            reverse("acquisition-list"),
            {"opportunity": str(self.opportunity.pk)},
        )
        self.assertEqual(hidden_list.status_code, status.HTTP_200_OK)
        self.assertEqual(hidden_list.data, [])

    def test_gate_notifications_and_audit_events_are_tenant_safe(self):
        updated = self._patch(
            {
                "status": "loi_drafted",
                "initial_offer_amount": "1300000.00",
            }
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(self.team_user)
        with self.captureOnCommitCallbacks(execute=True):
            submitted = self._gate("offer", "submit")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(self.owner)
        with self.captureOnCommitCallbacks(execute=True):
            approved = self._approve_gate("offer")
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        self.assertTrue(
            Notification.objects.filter(
                organization=self.organization,
                recipient=self.owner,
                related_resource_type="acquisition_gate_approval",
            ).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization,
                event_type="acquisition.gate_approved",
                metadata__opportunity_id=str(self.opportunity.pk),
            ).exists()
        )
