import uuid

from django.contrib.admin.sites import site
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models.deletion import ProtectedError
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from core.ai_services import create_ai_analysis, retry_ai_analysis
from core.approval_services import (
    APPROVAL_GATE_STAGE_KEYS,
    MATERIAL_OPPORTUNITY_FIELDS,
    MATERIAL_PARCEL_FIELDS,
)
from core.models import (
    Approval,
    AIAnalysis,
    AuditEvent,
    Membership,
    Opportunity,
    Organization,
    Parcel,
    StageRecord,
    StageTransition,
)
from core.tasks import execute_job

from .helpers import (
    parcel_payload,
    rent_scenario_payload,
    verified_user,
    workspace_for,
)


EXPECTED_GATE_KEYS = {
    "analyze_with_ai",
    "finance_project",
}
GATED_SEQUENCES = {2, 5}


class ApprovalWorkflowTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("owner@example.com")
        self.organization = workspace_for(self.owner, "Northstar Development")
        self.team_member = verified_user("workflow-staff@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.team_member,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.client.force_authenticate(self.owner)
        self.opportunity = self.create_opportunity()

    def create_opportunity(self, **kwargs):
        response = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(**kwargs),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return Opportunity.objects.get(pk=response.data["id"])

    def detail(self, opportunity=None):
        opportunity = opportunity or self.opportunity
        return self.client.get(
            reverse("opportunity-detail", args=[opportunity.pk])
        )

    def stage(self, response, sequence):
        return response.data["stages"][sequence - 1]

    def submit(self, sequence, opportunity=None, *, as_current_user=False):
        opportunity = opportunity or self.opportunity
        if not as_current_user:
            self.client.force_authenticate(self.team_member)
        response = self.client.post(
            reverse(
                "opportunity-submit-approval",
                args=[opportunity.pk, sequence],
            ),
            {},
            format="json",
        )
        if not as_current_user:
            self.client.force_authenticate(self.owner)
            if response.status_code == status.HTTP_200_OK:
                return self.detail(opportunity)
        return response

    def approve(
        self,
        sequence,
        *,
        opportunity=None,
        confirm_self_approval=True,
        comment="",
    ):
        opportunity = opportunity or self.opportunity
        return self.client.post(
            reverse(
                "opportunity-approve-approval",
                args=[opportunity.pk, sequence],
            ),
            {
                "comment": comment,
                "confirm_self_approval": confirm_self_approval,
            },
            format="json",
        )

    def reject(self, sequence, comment, opportunity=None):
        opportunity = opportunity or self.opportunity
        return self.client.post(
            reverse(
                "opportunity-reject-approval",
                args=[opportunity.pk, sequence],
            ),
            {"comment": comment},
            format="json",
        )

    def advance(self, sequence, opportunity=None):
        opportunity = opportunity or self.opportunity
        return self.client.post(
            reverse("opportunity-advance", args=[opportunity.pk]),
            {"from_stage": sequence},
            format="json",
        )

    def approve_financial_scenario(self, opportunity):
        created = self.client.post(
            reverse("financial-scenario-list"),
            rent_scenario_payload(
                opportunity.pk,
                name=f"{opportunity.name} Finance",
            ),
            format="json",
        )
        self.assertEqual(
            created.status_code,
            status.HTTP_201_CREATED,
            created.data,
        )
        scenario_id = created.data["id"]
        selected = self.client.post(
            reverse("financial-scenario-select", args=[scenario_id]),
            {},
            format="json",
        )
        self.assertEqual(selected.status_code, status.HTTP_200_OK, selected.data)
        submitted = self.client.post(
            reverse("financial-scenario-submit", args=[scenario_id]),
            {},
            format="json",
        )
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)
        approved = self.client.post(
            reverse("financial-scenario-approve", args=[scenario_id]),
            {"comment": "", "confirm_self_approval": True},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)

    def complete_ai_analysis(self, opportunity, *, force_new=False):
        opportunity.refresh_from_db()
        selected = opportunity.selected_ai_analysis
        if (
            selected
            and selected.status == AIAnalysis.Status.COMPLETED
            and not force_new
        ):
            return selected
        idempotency_key = f"approval-test-{uuid.uuid4()}"
        if selected:
            analysis, created = retry_ai_analysis(
                analysis=selected,
                actor=opportunity.created_by,
                idempotency_key=idempotency_key,
                enqueue=False,
            )
        else:
            analysis, created = create_ai_analysis(
                opportunity=opportunity,
                actor=opportunity.created_by,
                idempotency_key=idempotency_key,
                enqueue=False,
            )
        self.assertTrue(created)
        execute_job.run(str(analysis.job_id))
        analysis.refresh_from_db()
        opportunity.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.COMPLETED)
        self.assertEqual(opportunity.selected_ai_analysis_id, analysis.id)
        return analysis

    def advance_to(self, target_sequence, opportunity=None):
        opportunity = opportunity or self.opportunity
        response = self.detail(opportunity)
        for sequence in range(opportunity.current_stage, target_sequence):
            if sequence == 5:
                self.approve_financial_scenario(opportunity)
            elif sequence == 2:
                self.complete_ai_analysis(opportunity)
                submitted = self.submit(sequence, opportunity)
                self.assertEqual(
                    submitted.status_code,
                    status.HTTP_200_OK,
                    submitted.data,
                )
                approved = self.approve(sequence, opportunity=opportunity)
                self.assertEqual(
                    approved.status_code,
                    status.HTTP_200_OK,
                    approved.data,
                )
            elif sequence == 3:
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
                from core.models import Acquisition

                Acquisition.objects.filter(pk=acquisition.data["id"]).update(
                    status=Acquisition.Status.ACQUIRED,
                )
            elif sequence in GATED_SEQUENCES:
                submitted = self.submit(sequence, opportunity)
                self.assertEqual(
                    submitted.status_code,
                    status.HTTP_200_OK,
                    submitted.data,
                )
                approved = self.approve(sequence, opportunity=opportunity)
                self.assertEqual(
                    approved.status_code,
                    status.HTTP_200_OK,
                    approved.data,
                )
            response = self.advance(sequence, opportunity)
            self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
            opportunity.refresh_from_db()
        if target_sequence == 2:
            self.complete_ai_analysis(opportunity)
        return response

    def test_gate_keys_and_initial_stage_serialization_are_exact(self):
        self.assertEqual(APPROVAL_GATE_STAGE_KEYS, EXPECTED_GATE_KEYS)
        self.assertEqual(
            set(MATERIAL_OPPORTUNITY_FIELDS),
            {"name", "description"},
        )
        self.assertEqual(
            set(MATERIAL_PARCEL_FIELDS),
            {
                "address_line1",
                "address_line2",
                "city",
                "state",
                "postal_code",
                "county",
                "parcel_number",
                "lot_size_acres",
                "asking_price",
                "latitude",
                "longitude",
                "zoning_code",
                "notes",
            },
        )
        response = self.detail()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        required_keys = {
            stage["key"]
            for stage in response.data["stages"]
            if stage["requires_approval"]
        }
        self.assertEqual(required_keys, EXPECTED_GATE_KEYS)
        self.assertEqual(
            self.stage(response, 1)["approval_state"],
            "not_required",
        )
        self.assertEqual(
            self.stage(response, 1)["allowed_actions"],
            ["edit", "advance"],
        )
        self.assertEqual(
            self.stage(response, 2)["approval_state"],
            "editing",
        )
        self.assertEqual(self.stage(response, 2)["allowed_actions"], [])

    def test_unavailable_stages_block_placeholder_advancement(self):
        for sequence in (4, 6, 7, 8, 9):
            with self.subTest(sequence=sequence):
                opportunity = self.create_opportunity(
                    name=f"Unavailable {sequence}",
                    address=f"{sequence} Planned Street",
                )
                opportunity.stages.filter(is_legacy=False).update(
                    status=StageRecord.Status.LOCKED
                )
                opportunity.stages.filter(
                    sequence__lt=sequence,
                    is_legacy=False,
                ).update(status=StageRecord.Status.COMPLETED)
                opportunity.stages.filter(
                    sequence=sequence,
                    is_legacy=False,
                ).update(status=StageRecord.Status.CURRENT)
                opportunity.current_stage = sequence
                opportunity.save(update_fields=["current_stage", "updated_at"])
                bypass = self.advance(sequence, opportunity)
                self.assertEqual(
                    bypass.status_code,
                    status.HTTP_409_CONFLICT,
                    bypass.data,
                )
                self.assertEqual(bypass.data["code"], "stage_unavailable")

    def test_ungated_current_stage_advances_without_approval(self):
        response = self.advance(1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        transition = StageTransition.objects.get(
            opportunity=self.opportunity,
            from_stage__sequence=1,
        )
        self.assertIsNone(transition.approval)
        audit = AuditEvent.objects.get(
            event_type="opportunity.stage_advanced",
            object_id=str(self.opportunity.pk),
        )
        self.assertEqual(audit.metadata["stage_key"], "find_land")
        self.assertIsNone(audit.metadata["approval_id"])

    def test_requested_and_approved_states_control_actions_and_advance(self):
        self.advance_to(2)
        editing = self.detail()
        self.assertEqual(
            self.stage(editing, 2)["allowed_actions"],
            ["edit", "approve"],
        )
        submitted = self.submit(2)
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        stage = self.stage(submitted, 2)
        self.assertEqual(stage["approval_state"], "requested")
        self.assertEqual(stage["allowed_actions"], ["approve", "reject"])

        pending_advance = self.advance(2)
        self.assertEqual(
            pending_advance.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(pending_advance.data["code"], "approval_requested")

        approved = self.approve(2)
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        stage = self.stage(approved, 2)
        self.assertEqual(stage["approval_state"], "approved")
        self.assertEqual(stage["allowed_actions"], ["edit", "advance"])
        self.assertFalse(stage["approval"]["is_self_approval"])
        self.assertFalse(stage["approval"]["self_approval_confirmed"])

        advanced = self.advance(2)
        self.assertEqual(advanced.status_code, status.HTTP_200_OK, advanced.data)
        approval = Approval.objects.get(stage_record__sequence=2)
        transition = StageTransition.objects.get(
            opportunity=self.opportunity,
            from_stage__sequence=2,
        )
        self.assertEqual(transition.approval, approval)
        event = AuditEvent.objects.get(
            event_type="opportunity.stage_advanced",
            object_id=str(self.opportunity.pk),
            metadata__stage_key="analyze_with_ai",
        )
        self.assertEqual(event.metadata["approval_id"], str(approval.pk))

    def test_owner_makes_direct_decision_with_snapshot_acknowledgement(self):
        self.advance_to(2)
        missing = self.approve(2, confirm_self_approval=False)
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Approval.objects.exists())

        accepted = self.approve(2, confirm_self_approval=True)
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        approval = Approval.objects.get()
        self.assertEqual(approval.status, Approval.Status.APPROVED)
        self.assertTrue(approval.direct_owner_decision)
        self.assertTrue(approval.self_approval_confirmed)
        self.assertTrue(approval.material_snapshot)
        self.assertFalse(
            AuditEvent.objects.filter(event_type="approval.requested").exists()
        )

    def test_team_member_can_submit_but_only_owner_can_decide(self):
        self.advance_to(2)
        team_member = verified_user("team@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=team_member,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.client.force_authenticate(team_member)
        submitted = self.submit(2, as_current_user=True)
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        self.assertEqual(self.stage(submitted, 2)["allowed_actions"], [])
        forbidden = self.approve(2, confirm_self_approval=False)
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)
        forbidden_rejection = self.reject(2, "Team members cannot decide.")
        self.assertEqual(
            forbidden_rejection.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.client.force_authenticate(self.owner)
        approved = self.approve(2, confirm_self_approval=False)
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        summary = self.stage(approved, 2)["approval"]
        self.assertFalse(summary["is_self_approval"])
        self.assertFalse(summary["self_approval_confirmed"])

    def test_viewer_has_no_actions_and_cannot_submit(self):
        self.advance_to(2)
        viewer = verified_user("viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=viewer,
            role=Membership.Role.VIEWER,
        )
        self.client.force_authenticate(viewer)
        detail = self.detail()
        self.assertEqual(self.stage(detail, 2)["allowed_actions"], [])
        submitted = self.submit(2, as_current_user=True)
        self.assertEqual(submitted.status_code, status.HTTP_403_FORBIDDEN)
        approve = self.approve(2, confirm_self_approval=False)
        self.assertEqual(approve.status_code, status.HTTP_403_FORBIDDEN)
        reject = self.reject(2, "Viewers cannot decide.")
        self.assertEqual(reject.status_code, status.HTTP_403_FORBIDDEN)

    def test_future_gated_stage_cannot_be_submitted(self):
        submitted = self.submit(2)
        self.assertEqual(submitted.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(submitted.data["code"], "stage_not_current")
        self.assertFalse(Approval.objects.exists())
        self.assertFalse(
            AuditEvent.objects.filter(event_type="approval.requested").exists()
        )

    def test_rejection_requires_comment_keeps_stage_current_and_can_resubmit(self):
        self.advance_to(2)
        self.submit(2)
        missing = self.reject(2, "   ")
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        rejected = self.reject(2, "Zoning evidence is incomplete.")
        self.assertEqual(rejected.status_code, status.HTTP_200_OK)
        stage = self.stage(rejected, 2)
        self.assertEqual(stage["approval_state"], "rejected")
        self.assertEqual(stage["allowed_actions"], ["edit", "approve"])
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.current_stage, 2)
        analysis = self.opportunity.selected_ai_analysis
        analysis.refresh_from_db()
        self.assertEqual(
            analysis.review_status,
            AIAnalysis.ReviewStatus.REJECTED,
        )
        self.assertEqual(analysis.reviewed_by, self.owner)

        blocked = self.advance(2)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_rejected")

        resubmitted = self.submit(2)
        self.assertEqual(resubmitted.status_code, status.HTTP_200_OK)
        stage = self.stage(resubmitted, 2)
        self.assertEqual(stage["approval_state"], "requested")
        self.assertEqual(stage["approval"]["attempt"], 2)
        analysis.refresh_from_db()
        self.assertEqual(
            analysis.review_status,
            AIAnalysis.ReviewStatus.PENDING_APPROVAL,
        )
        self.assertIsNone(analysis.reviewed_by)

    def test_duplicate_and_terminal_actions_return_conflict(self):
        self.advance_to(2)
        self.submit(2)
        duplicate = self.submit(2)
        self.assertEqual(duplicate.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(duplicate.data["code"], "approval_already_requested")
        self.approve(2)
        duplicate_approval = self.approve(2)
        self.assertEqual(
            duplicate_approval.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(
            duplicate_approval.data["code"],
            "approval_already_approved",
        )
        duplicate_submit = self.submit(2)
        self.assertEqual(duplicate_submit.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            duplicate_submit.data["code"],
            "approval_already_approved",
        )

    def test_material_edit_stales_requested_approval_and_same_value_does_not(self):
        self.advance_to(2)
        self.submit(2)
        unchanged = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {
                "name": self.opportunity.name,
                "parcel": {"asking_price": "1450000.00"},
            },
            format="json",
        )
        self.assertEqual(unchanged.status_code, status.HTTP_200_OK)
        approval = Approval.objects.get()
        approval.refresh_from_db()
        self.assertIsNone(approval.stale_at)
        self.assertFalse(
            AuditEvent.objects.filter(event_type="approval.stale").exists()
        )

        changed = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {
                "name": "Cedar Ridge Material Revision",
                "parcel": {"notes": "Updated underwriting assumption."},
            },
            format="json",
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK, changed.data)
        stage = self.stage(changed, 2)
        self.assertEqual(stage["approval_state"], "stale")
        self.assertEqual(stage["allowed_actions"], ["edit"])
        approval.refresh_from_db()
        self.assertIsNotNone(approval.stale_at)
        analysis = self.opportunity.selected_ai_analysis
        analysis.refresh_from_db()
        self.assertEqual(
            analysis.review_status,
            AIAnalysis.ReviewStatus.STALE,
        )
        stale_event = AuditEvent.objects.get(event_type="approval.stale")
        self.assertIn("opportunity.name", stale_event.metadata["changed_fields"])
        self.assertIn("parcel.notes", stale_event.metadata["changed_fields"])

        cannot_decide = self.approve(2)
        self.assertEqual(cannot_decide.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(cannot_decide.data["code"], "approval_stale")
        stale_submit = self.submit(2)
        self.assertEqual(stale_submit.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(stale_submit.data["code"], "ai_analysis_required")
        self.complete_ai_analysis(self.opportunity, force_new=True)
        resubmitted = self.submit(2)
        self.assertEqual(
            self.stage(resubmitted, 2)["approval"]["attempt"],
            2,
        )

    def test_material_edit_stales_historical_approved_record(self):
        self.advance_to(2)
        self.submit(2)
        self.approve(2)
        self.advance(2)
        approvals = list(Approval.objects.order_by("attempt", "stage_record__sequence"))
        self.assertEqual(len(approvals), 1)
        self.assertTrue(all(item.status == Approval.Status.APPROVED for item in approvals))

        changed = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {"description": "A materially revised development program."},
            format="json",
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK)
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.current_stage, 3)
        self.assertEqual(
            Approval.objects.filter(stale_at__isnull=False).count(),
            1,
        )
        self.assertEqual(
            AuditEvent.objects.filter(event_type="approval.stale").count(),
            1,
        )
        historical = Approval.objects.get(stage_record__sequence=2)
        self.assertEqual(historical.status, Approval.Status.APPROVED)
        self.assertIsNotNone(historical.decided_at)
        self.assertEqual(
            StageTransition.objects.get(
                opportunity=self.opportunity,
                from_stage__sequence=2,
            ).approval,
            historical,
        )

    def test_changing_data_back_does_not_revive_stale_approval(self):
        self.advance_to(2)
        original_name = self.opportunity.name
        self.submit(2)
        self.approve(2)
        first_change = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {"name": "Temporary Material Name"},
            format="json",
        )
        self.assertEqual(first_change.status_code, status.HTTP_200_OK)
        reverted = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {"name": original_name},
            format="json",
        )
        self.assertEqual(reverted.status_code, status.HTTP_200_OK)
        approval = Approval.objects.get()
        self.assertEqual(approval.effective_state, "stale")
        self.assertEqual(
            AuditEvent.objects.filter(event_type="approval.stale").count(),
            1,
        )
        blocked = self.advance(2)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)

    def test_current_stage_data_change_is_detected_before_advance(self):
        self.advance_to(2)
        self.submit(2)
        self.approve(2)
        stage = self.opportunity.stages.get(sequence=2)
        stage.data = {"analysis_version": 2}
        stage.save(update_fields=["data", "updated_at"])

        blocked = self.advance(2)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_stale")
        approval = Approval.objects.get()
        self.assertEqual(approval.effective_state, "stale")
        stale_event = AuditEvent.objects.get(event_type="approval.stale")
        self.assertEqual(
            stale_event.metadata["changed_fields"],
            ["material_digest"],
        )

    def test_approval_decision_and_deletion_are_immutable(self):
        self.advance_to(2)
        self.submit(2)
        self.approve(2)
        approval = Approval.objects.get()
        approval.comment = "Attempted rewrite"
        with self.assertRaises(DjangoValidationError):
            approval.save()
        with self.assertRaises(DjangoValidationError):
            Approval.objects.filter(pk=approval.pk).update(comment="rewrite")
        with self.assertRaises(DjangoValidationError):
            Approval.objects.filter(pk=approval.pk).delete()
        with self.assertRaises(DjangoValidationError):
            approval.delete()
        with self.assertRaises(ProtectedError):
            self.owner.delete()

    def test_lifecycle_models_are_read_only_in_admin(self):
        lifecycle_models = [
            Opportunity,
            Parcel,
            StageRecord,
            StageTransition,
            Approval,
            AuditEvent,
        ]
        for model in lifecycle_models:
            model_admin = site._registry[model]
            with self.subTest(model=model.__name__):
                self.assertFalse(model_admin.has_add_permission(None))
                self.assertFalse(model_admin.has_change_permission(None))
                self.assertFalse(model_admin.has_delete_permission(None))
                self.assertEqual(
                    set(model_admin.get_readonly_fields(None)),
                    {field.name for field in model._meta.fields},
                )

    def test_model_defensively_enforces_self_confirmation_and_tenant_links(self):
        self.advance_to(2)
        stage = self.opportunity.stages.get(sequence=2)
        analysis = self.opportunity.selected_ai_analysis
        approval = Approval.objects.create(
            organization=self.organization,
            opportunity=self.opportunity,
            stage_record=stage,
            ai_analysis=analysis,
            attempt=1,
            material_digest="a" * 64,
            requested_by=self.owner,
        )
        approval.status = Approval.Status.APPROVED
        approval.decided_by = self.owner
        approval.decided_at = timezone.now()
        with self.assertRaises(DjangoValidationError):
            approval.save()

        other_org = Organization.objects.create(name="Other Workspace")
        with self.assertRaises(DjangoValidationError):
            Approval.objects.create(
                organization=other_org,
                opportunity=self.opportunity,
                stage_record=stage,
                ai_analysis=analysis,
                attempt=2,
                material_digest="b" * 64,
                requested_by=self.owner,
            )

    def test_cross_workspace_approval_endpoints_are_404_and_audits_isolated(self):
        self.advance_to(2)
        other_owner = verified_user("other-owner@example.com")
        other_org = workspace_for(other_owner, "Other Development")
        self.client.force_authenticate(other_owner)
        other_opportunity = self.create_opportunity(
            name="Other Opportunity",
            address="20 Other Street",
        )
        self.advance_to(2, other_opportunity)
        self.client.force_authenticate(self.owner)

        foreign_submit = self.submit(2, other_opportunity)
        self.assertEqual(foreign_submit.status_code, status.HTTP_404_NOT_FOUND)
        foreign_approve = self.approve(2, opportunity=other_opportunity)
        self.assertEqual(foreign_approve.status_code, status.HTTP_404_NOT_FOUND)
        foreign_reject = self.reject(
            2,
            "Not this workspace.",
            opportunity=other_opportunity,
        )
        self.assertEqual(foreign_reject.status_code, status.HTTP_404_NOT_FOUND)
        audit = self.client.get(reverse("audit-event-list"))
        self.assertEqual(audit.status_code, status.HTTP_200_OK)
        other_opportunity_id = str(other_opportunity.pk)
        self.assertTrue(
            all(
                event["object_id"] != other_opportunity_id
                and event["metadata"].get("opportunity_id")
                != other_opportunity_id
                for event in audit.data
            )
        )
        self.assertFalse(
            AuditEvent.objects.filter(
                organization=self.organization,
                metadata__opportunity_id=other_opportunity_id,
            ).exists()
        )
        self.assertEqual(other_opportunity.organization, other_org)

    def test_all_approval_lifecycle_events_are_audited(self):
        self.advance_to(2)
        self.submit(2)
        self.reject(2, "Revise the assumptions.")
        self.submit(2)
        self.approve(2)
        self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {"name": "Revised for stale audit"},
            format="json",
        )
        event_types = list(
            AuditEvent.objects.filter(
                event_type__startswith="approval."
            ).values_list("event_type", flat=True)
        )
        self.assertEqual(event_types.count("approval.requested"), 2)
        self.assertEqual(event_types.count("approval.rejected"), 1)
        self.assertEqual(event_types.count("approval.approved"), 1)
        self.assertEqual(event_types.count("approval.stale"), 1)
