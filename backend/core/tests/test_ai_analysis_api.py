import uuid

from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.ai.schema import UNVERIFIED_NOTICE
from core.ai_services import (
    execute_ai_analysis_job,
    sync_ai_analysis_retry,
)
from core.approval_services import approval_material_snapshot
from core.job_services import begin_job_attempt, complete_job, fail_job
from core.models import AIAnalysis, Approval, Job, Membership, Opportunity

from .helpers import parcel_payload, verified_user, workspace_for


class AIAnalysisApiTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("ai-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "AI Development",
        )
        self.team_member = verified_user("ai-team@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.team_member,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("ai-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.other_owner = verified_user("ai-other@example.com")
        self.other_organization = workspace_for(
            self.other_owner,
            "Other AI Development",
        )

        self.client.force_authenticate(self.owner)
        self.opportunity = self.create_stage_two_opportunity(
            name="AI Parcel",
            address="2200 Analysis Avenue",
        )

    def create_stage_two_opportunity(self, **kwargs):
        created = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(**kwargs),
            format="json",
        )
        self.assertEqual(
            created.status_code,
            status.HTTP_201_CREATED,
            created.data,
        )
        advanced = self.client.post(
            reverse("opportunity-advance", args=[created.data["id"]]),
            {"from_stage": 1},
            format="json",
        )
        self.assertEqual(
            advanced.status_code,
            status.HTTP_200_OK,
            advanced.data,
        )
        return Opportunity.objects.get(pk=created.data["id"])

    def create_analysis(
        self,
        *,
        opportunity=None,
        idempotency_key=None,
        execute=False,
    ):
        opportunity = opportunity or self.opportunity
        idempotency_key = idempotency_key or f"analysis-{uuid.uuid4()}"
        response = self.client.post(
            reverse("ai-analysis-list"),
            {
                "opportunity": str(opportunity.pk),
                "idempotency_key": idempotency_key,
            },
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )
        analysis = AIAnalysis.objects.get(pk=response.data["id"])
        if execute:
            self.complete_analysis(analysis)
        return response, analysis

    def complete_analysis(self, analysis):
        job = begin_job_attempt(analysis.job_id)
        self.assertIsNotNone(job)
        execute_ai_analysis_job(job)
        complete_job(job.pk)
        analysis.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.COMPLETED)
        return analysis

    def retry_analysis(
        self,
        analysis,
        *,
        idempotency_key=None,
        execute=False,
    ):
        idempotency_key = idempotency_key or f"analysis-retry-{uuid.uuid4()}"
        response = self.client.post(
            reverse("ai-analysis-retry", args=[analysis.pk]),
            {"idempotency_key": idempotency_key},
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )
        retried = AIAnalysis.objects.get(pk=response.data["id"])
        if execute:
            self.complete_analysis(retried)
        return response, retried

    def stage_two(self):
        detail = self.client.get(
            reverse("opportunity-detail", args=[self.opportunity.pk])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        return detail.data["stages"][1]

    def test_completed_analysis_exposes_only_safe_structured_output(self):
        created, analysis = self.create_analysis(execute=True)
        self.assertFalse(created.data["idempotent_replay"])

        detail = self.client.get(
            reverse("ai-analysis-detail", args=[analysis.pk])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["status"], AIAnalysis.Status.COMPLETED)
        self.assertEqual(detail.data["version"], 1)
        self.assertTrue(detail.data["is_selected"])
        self.assertEqual(detail.data["provider"], "deterministic_fake")
        self.assertEqual(detail.data["model"], "deterministic-fake-v1")
        self.assertEqual(
            detail.data["result"]["verification_notice"],
            UNVERIFIED_NOTICE,
        )
        self.assertEqual(
            set(detail.data["result"]),
            {
                "verdict",
                "executive_summary",
                "estimated_yield",
                "assumptions",
                "unknown_information",
                "market_considerations",
                "risks",
                "mitigations",
                "recommended_next_actions",
                "verification_notice",
            },
        )
        self.assertGreater(detail.data["usage"]["total_tokens"], 0)
        self.assertEqual(detail.data["job"]["status"], Job.Status.COMPLETED)
        self.assertEqual(detail.data["job"]["progress"], 100)
        self.assertEqual(detail.data["allowed_actions"], ["retry"])
        serialized = str(detail.data).lower()
        for hidden_name in (
            "request_fingerprint",
            "input_hash",
            "result_hash",
            "task_id",
            "provider_secret",
            "api_key",
            "raw_exception",
        ):
            self.assertNotIn(hidden_name, serialized)

    def test_idempotency_replays_one_analysis_and_one_job(self):
        key = "same-analysis-request"
        first, analysis = self.create_analysis(idempotency_key=key)
        replay = self.client.post(
            reverse("ai-analysis-list"),
            {
                "opportunity": str(self.opportunity.pk),
                "idempotency_key": key,
            },
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_200_OK, replay.data)
        self.assertTrue(replay.data["idempotent_replay"])
        self.assertEqual(replay.data["id"], first.data["id"])
        self.assertEqual(AIAnalysis.objects.count(), 1)
        self.assertEqual(Job.objects.filter(job_type=Job.Type.AI_ANALYSIS).count(), 1)

        other_opportunity = self.create_stage_two_opportunity(
            name="Different Input",
            address="2201 Analysis Avenue",
        )
        conflict = self.client.post(
            reverse("ai-analysis-list"),
            {
                "opportunity": str(other_opportunity.pk),
                "idempotency_key": key,
            },
            format="json",
        )
        self.assertEqual(conflict.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(conflict.data["code"], "idempotency_conflict")
        self.assertNotIn("fingerprint", str(conflict.data).lower())
        analysis.refresh_from_db()
        self.assertEqual(analysis.opportunity, self.opportunity)

    def test_roles_and_workspace_isolation_cover_every_mutation(self):
        self.client.force_authenticate(self.team_member)
        _, team_analysis = self.create_analysis()

        self.client.force_authenticate(self.viewer)
        listing = self.client.get(
            reverse("ai-analysis-list"),
            {"opportunity": str(self.opportunity.pk)},
        )
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(len(listing.data), 1)
        self.assertEqual(listing.data[0]["allowed_actions"], [])
        denied_create = self.client.post(
            reverse("ai-analysis-list"),
            {
                "opportunity": str(self.opportunity.pk),
                "idempotency_key": "viewer-create",
            },
            format="json",
        )
        self.assertEqual(denied_create.status_code, status.HTTP_403_FORBIDDEN)
        denied_cancel = self.client.post(
            reverse("ai-analysis-cancel", args=[team_analysis.pk]),
            {},
            format="json",
        )
        self.assertEqual(denied_cancel.status_code, status.HTTP_403_FORBIDDEN)
        denied_retry = self.client.post(
            reverse("ai-analysis-retry", args=[team_analysis.pk]),
            {"idempotency_key": "viewer-retry"},
            format="json",
        )
        self.assertEqual(denied_retry.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.other_owner)
        self.assertEqual(
            self.client.get(reverse("ai-analysis-list")).data,
            [],
        )
        for route_name in (
            "ai-analysis-detail",
            "ai-analysis-cancel",
            "ai-analysis-retry",
        ):
            method = self.client.get if route_name == "ai-analysis-detail" else self.client.post
            payload = (
                {"idempotency_key": "foreign-retry"}
                if route_name == "ai-analysis-retry"
                else {}
            )
            response = method(
                reverse(route_name, args=[team_analysis.pk]),
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        foreign_create = self.client.post(
            reverse("ai-analysis-list"),
            {
                "opportunity": str(self.opportunity.pk),
                "idempotency_key": "foreign-create",
            },
            format="json",
        )
        self.assertEqual(foreign_create.status_code, status.HTTP_404_NOT_FOUND)

    def test_retry_versions_and_failed_rerun_preserve_last_valid_result(self):
        _, first = self.create_analysis(execute=True)
        first.refresh_from_db()
        original_result = first.result

        retry_key = "failed-rerun-v2"
        retry_response, second = self.retry_analysis(
            first,
            idempotency_key=retry_key,
        )
        self.assertEqual(retry_response.data["version"], 2)
        self.assertEqual(
            str(retry_response.data["source_analysis"]),
            str(first.pk),
        )
        replay = self.client.post(
            reverse("ai-analysis-retry", args=[first.pk]),
            {"idempotency_key": retry_key},
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        self.assertTrue(replay.data["idempotent_replay"])
        self.assertEqual(replay.data["id"], retry_response.data["id"])
        self.assertEqual(
            AIAnalysis.objects.filter(opportunity=self.opportunity).count(),
            2,
        )
        running_job = begin_job_attempt(second.job_id)
        sync_ai_analysis_retry(
            job=running_job,
            code="provider_refusal",
            message="The provider declined this request.",
            will_retry=False,
        )
        fail_job(
            running_job.pk,
            code="provider_refusal",
            message="The provider declined this request.",
        )
        second.refresh_from_db()
        self.opportunity.refresh_from_db()
        self.assertEqual(second.status, AIAnalysis.Status.FAILED)
        self.assertEqual(self.opportunity.selected_ai_analysis_id, first.id)
        self.assertEqual(first.result, original_result)

        third_response, third = self.retry_analysis(second, execute=True)
        self.assertEqual(third_response.data["version"], 3)
        self.assertEqual(third.source_analysis_id, second.id)
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.selected_ai_analysis_id, third.id)

    def test_stage_two_requires_exact_selected_completed_analysis_approval(self):
        before = self.stage_two()
        self.assertEqual(before["allowed_actions"], ["edit"])
        missing = self.client.post(
            reverse(
                "opportunity-submit-approval",
                args=[self.opportunity.pk, 2],
            ),
            {},
            format="json",
        )
        self.assertEqual(missing.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(missing.data["code"], "ai_analysis_required")

        _, analysis = self.create_analysis(execute=True)
        ready = self.stage_two()
        self.assertEqual(ready["allowed_actions"], ["edit", "submit"])
        submitted = self.client.post(
            reverse(
                "opportunity-submit-approval",
                args=[self.opportunity.pk, 2],
            ),
            {},
            format="json",
        )
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        self.assertEqual(
            submitted.data["stages"][1]["approval"]["ai_analysis_id"],
            str(analysis.pk),
        )
        analysis.refresh_from_db()
        self.assertEqual(
            analysis.review_status,
            AIAnalysis.ReviewStatus.PENDING_APPROVAL,
        )
        bypass = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 2},
            format="json",
        )
        self.assertEqual(bypass.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(bypass.data["code"], "approval_requested")

        unconfirmed = self.client.post(
            reverse(
                "opportunity-approve-approval",
                args=[self.opportunity.pk, 2],
            ),
            {"confirm_self_approval": False},
            format="json",
        )
        self.assertEqual(unconfirmed.status_code, status.HTTP_400_BAD_REQUEST)
        approved = self.client.post(
            reverse(
                "opportunity-approve-approval",
                args=[self.opportunity.pk, 2],
            ),
            {
                "confirm_self_approval": True,
                "comment": "Human review completed.",
            },
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        analysis.refresh_from_db()
        self.assertEqual(
            analysis.review_status,
            AIAnalysis.ReviewStatus.APPROVED,
        )
        self.assertEqual(analysis.reviewed_by, self.owner)
        advanced = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 2},
            format="json",
        )
        self.assertEqual(advanced.status_code, status.HTTP_200_OK, advanced.data)
        approval = Approval.objects.get(stage_record__sequence=2)
        self.assertEqual(approval.ai_analysis, analysis)
        self.opportunity.refresh_from_db()
        snapshot = approval_material_snapshot(
            self.opportunity,
            approval.stage_record,
        )["ai_analysis"]
        self.assertEqual(
            snapshot,
            {
                "id": str(analysis.pk),
                "version": analysis.version,
                "provider": analysis.provider,
                "model": analysis.model_name,
                "prompt_version": analysis.prompt_version,
                "schema_version": analysis.schema_version,
                "result_hash": analysis.result_hash,
            },
        )

    def test_material_input_change_requires_a_new_completed_version(self):
        _, first = self.create_analysis(execute=True)
        changed = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity.pk]),
            {"parcel": {"notes": "Materially changed after analysis."}},
            format="json",
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK, changed.data)
        self.assertEqual(
            str(changed.data["selected_ai_analysis"]),
            str(first.pk),
        )
        self.assertEqual(changed.data["stages"][1]["allowed_actions"], ["edit"])
        blocked = self.client.post(
            reverse(
                "opportunity-submit-approval",
                args=[self.opportunity.pk, 2],
            ),
            {},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "ai_analysis_required")
        historical_result = self.client.get(
            reverse("ai-analysis-detail", args=[first.pk]),
        )
        self.assertEqual(
            historical_result.status_code,
            status.HTTP_200_OK,
            historical_result.data,
        )
        self.assertFalse(historical_result.data["input_is_current"])

        _, second = self.retry_analysis(first, execute=True)
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.selected_ai_analysis_id, second.id)
        self.assertEqual(self.stage_two()["allowed_actions"], ["edit", "submit"])
        current_result = self.client.get(
            reverse("ai-analysis-detail", args=[second.pk]),
        )
        self.assertEqual(
            current_result.status_code,
            status.HTTP_200_OK,
            current_result.data,
        )
        self.assertTrue(current_result.data["input_is_current"])

    def test_new_selected_result_stales_prior_approval_and_blocks_bypass(self):
        _, first = self.create_analysis(execute=True)
        submitted = self.client.post(
            reverse(
                "opportunity-submit-approval",
                args=[self.opportunity.pk, 2],
            ),
            {},
            format="json",
        )
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        approved = self.client.post(
            reverse(
                "opportunity-approve-approval",
                args=[self.opportunity.pk, 2],
            ),
            {"confirm_self_approval": True},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)

        _, second = self.retry_analysis(first, execute=True)
        approval = Approval.objects.get(stage_record__sequence=2)
        approval.refresh_from_db()
        first.refresh_from_db()
        self.assertIsNotNone(approval.stale_at)
        self.assertEqual(
            first.review_status,
            AIAnalysis.ReviewStatus.STALE,
        )
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.selected_ai_analysis_id, second.id)
        self.assertEqual(self.stage_two()["allowed_actions"], ["edit", "submit"])

        bypass = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 2},
            format="json",
        )
        self.assertEqual(bypass.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(bypass.data["code"], "approval_stale")

    def test_cancellation_is_safe_idempotent_and_persisted(self):
        _, analysis = self.create_analysis()
        cancelled = self.client.post(
            reverse("ai-analysis-cancel", args=[analysis.pk]),
            {},
            format="json",
        )
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK)
        self.assertEqual(cancelled.data["status"], AIAnalysis.Status.CANCELLED)
        self.assertEqual(cancelled.data["job"]["status"], Job.Status.CANCELLED)
        self.assertEqual(cancelled.data["allowed_actions"], ["retry"])
        repeated = self.client.post(
            reverse("ai-analysis-cancel", args=[analysis.pk]),
            {},
            format="json",
        )
        self.assertEqual(repeated.status_code, status.HTTP_200_OK)

        _, completed = self.create_analysis(execute=True)
        terminal = self.client.post(
            reverse("ai-analysis-cancel", args=[completed.pk]),
            {},
            format="json",
        )
        self.assertEqual(terminal.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(terminal.data["code"], "analysis_not_cancellable")

    @override_settings(AI_ANALYSIS_MONTHLY_RUN_LIMIT=1)
    def test_usage_summary_is_tenant_scoped_and_limits_return_429(self):
        usage_before = self.client.get(reverse("ai-analysis-usage"))
        self.assertEqual(usage_before.status_code, status.HTTP_200_OK)
        self.assertEqual(usage_before.data["runs_used"], 0)
        self.assertEqual(usage_before.data["runs_remaining"], 1)

        self.create_analysis(idempotency_key="limited-first")
        usage_after = self.client.get(reverse("ai-analysis-usage"))
        self.assertEqual(usage_after.data["runs_used"], 1)
        self.assertEqual(usage_after.data["runs_remaining"], 0)
        self.assertEqual(
            set(usage_after.data),
            {
                "period_start",
                "period_end",
                "runs_used",
                "run_limit",
                "runs_remaining",
                "estimated_cost_usd",
                "estimated_cost_limit_usd",
                "estimated_cost_remaining_usd",
            },
        )
        limited = self.client.post(
            reverse("ai-analysis-list"),
            {
                "opportunity": str(self.opportunity.pk),
                "idempotency_key": "limited-second",
            },
            format="json",
        )
        self.assertEqual(limited.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(
            limited.data["code"],
            "monthly_analysis_limit_reached",
        )

        self.client.force_authenticate(self.other_owner)
        other_usage = self.client.get(reverse("ai-analysis-usage"))
        self.assertEqual(other_usage.status_code, status.HTTP_200_OK)
        self.assertEqual(other_usage.data["runs_used"], 0)
