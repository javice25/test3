from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone

from core.ai import (
    AIProvider,
    AIProviderError,
    AIProviderInvalidOutputError,
    AIProviderRateLimitError,
    AIProviderRefusalError,
    AIProviderResponse,
    AIProviderTimeoutError,
    AIProviderUnavailableError,
    AIProviderUsage,
)
from core.ai.schema import RESULT_KEYS, UNVERIFIED_NOTICE, validate_ai_result
from core.ai_services import (
    AIAnalysisConflict,
    AIAnalysisLimitExceeded,
    ai_analysis_matches_current_inputs,
    ai_usage_summary,
    create_ai_analysis,
    _transition_analysis_running,
    retry_ai_analysis,
)
from core.job_services import _publish_job, cancel_job
from core.models import (
    AIAnalysis,
    AuditEvent,
    Job,
    Opportunity,
    Parcel,
)
from core.tasks import cleanup_expired_jobs, execute_job

from .ai_providers import DeterministicFakeAIProvider
from .helpers import verified_user, workspace_for


class TimeoutProvider(AIProvider):
    provider_name = "timeout_provider"

    def analyze(self, **kwargs):
        raise AIProviderTimeoutError()


class RateLimitProvider(AIProvider):
    provider_name = "rate_limit_provider"

    def analyze(self, **kwargs):
        raise AIProviderRateLimitError()


class UnavailableProvider(AIProvider):
    provider_name = "unavailable_provider"

    def analyze(self, **kwargs):
        raise AIProviderUnavailableError()


class RefusalProvider(AIProvider):
    provider_name = "refusal_provider"

    def analyze(self, **kwargs):
        raise AIProviderRefusalError()


class GenericFailureProvider(AIProvider):
    provider_name = "generic_failure_provider"

    def analyze(self, **kwargs):
        raise AIProviderError()


class InvalidOutputProvider(AIProvider):
    provider_name = "invalid_output_provider"

    def analyze(self, **kwargs):
        return AIProviderResponse(
            result={"verdict": "proceed"},
            usage=AIProviderUsage(input_tokens=10, output_tokens=10),
        )


class ParcelChangingProvider(DeterministicFakeAIProvider):
    provider_name = "parcel_changing_provider"

    def analyze(self, **kwargs):
        opportunity_id = kwargs["input_snapshot"]["opportunity_id"]
        Parcel.objects.filter(opportunity_id=opportunity_id).update(
            notes="Changed while the provider was running."
        )
        return super().analyze(**kwargs)


class CancellingProvider(DeterministicFakeAIProvider):
    provider_name = "cancelling_provider"

    def analyze(self, **kwargs):
        analysis = AIAnalysis.objects.select_related(
            "job",
            "created_by",
        ).get(
            opportunity_id=kwargs["input_snapshot"]["opportunity_id"],
            status=AIAnalysis.Status.RUNNING,
        )
        cancel_job(job=analysis.job, actor=analysis.created_by)
        return super().analyze(**kwargs)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=False,
    CELERY_TASK_STORE_EAGER_RESULT=True,
    CELERY_BROKER_URL="memory://",
    CELERY_RESULT_BACKEND="cache+memory://",
    BACKGROUND_JOB_MAX_ATTEMPTS=3,
    BACKGROUND_JOB_RETRY_BACKOFF_SECONDS=1,
    BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS=2,
    AI_ANALYSIS_MONTHLY_RUN_LIMIT=100,
    AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD=Decimal("100.000000"),
    AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD=Decimal("0.000000"),
    AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD=Decimal("0.000000"),
    AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD=Decimal("0.000000"),
)
class AIAnalysisCoreTests(TestCase):
    def setUp(self):
        self.owner = verified_user("ai-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Northstar Development",
        )
        self.opportunity = Opportunity.objects.create(
            organization=self.organization,
            name="Cedar Ridge",
            description="Manual parcel opportunity",
            current_stage=2,
            created_by=self.owner,
        )
        Parcel.objects.create(
            opportunity=self.opportunity,
            address_line1="1250 Cedar Avenue",
            city="Austin",
            state="TX",
            postal_code="78701",
            county="Travis",
            parcel_number="PID-1001",
            lot_size_acres=Decimal("8.2500"),
            asking_price=Decimal("1450000.00"),
            latitude=Decimal("30.267200"),
            longitude=Decimal("-97.743100"),
            zoning_code="SF-3",
            notes="Entered manually.",
        )

    def create_analysis(
        self,
        *,
        key="analysis-1",
        provider="core.tests.ai_providers.DeterministicFakeAIProvider",
        source_analysis=None,
    ):
        with override_settings(AI_ANALYSIS_PROVIDER_CLASS=provider):
            return create_ai_analysis(
                opportunity=self.opportunity,
                actor=self.owner,
                idempotency_key=key,
                source_analysis=source_analysis,
                enqueue=False,
            )

    def execute(self, analysis, *, provider=None):
        provider = (
            provider
            or "core.tests.ai_providers.DeterministicFakeAIProvider"
        )
        with override_settings(AI_ANALYSIS_PROVIDER_CLASS=provider):
            return execute_job.apply(
                args=[str(analysis.job_id)],
                throw=False,
            )

    def events(self, analysis):
        return list(
            AuditEvent.objects.filter(
                object_id=str(analysis.pk),
            )
            .order_by("occurred_at")
            .values_list("event_type", flat=True)
        )

    def test_fake_result_is_strict_complete_and_never_uses_external_data(self):
        analysis, created = self.create_analysis()
        self.assertTrue(created)
        result = self.execute(analysis)
        self.assertTrue(result.successful(), result.result)

        analysis.refresh_from_db()
        self.opportunity.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.COMPLETED)
        self.assertEqual(analysis.review_status, AIAnalysis.ReviewStatus.UNREVIEWED)
        self.assertEqual(set(analysis.result), RESULT_KEYS)
        self.assertEqual(
            analysis.result["verification_notice"],
            UNVERIFIED_NOTICE,
        )
        self.assertEqual(
            analysis.result["verdict"],
            "insufficient_information",
        )
        self.assertTrue(
            all(
                gap in " ".join(analysis.result["unknown_information"]).lower()
                for gap in ("zoning", "title", "market", "legal", "regulatory")
            )
        )
        self.assertEqual(
            self.opportunity.selected_ai_analysis_id,
            analysis.pk,
        )
        self.assertEqual(analysis.job.status, Job.Status.COMPLETED)
        self.assertEqual(
            self.events(analysis),
            [
                "ai_analysis.queued",
                "ai_analysis.running",
                "ai_analysis.completed",
            ],
        )

    def test_running_transition_locks_only_the_analysis_row(self):
        analysis, created = self.create_analysis(key="lock-scope")
        self.assertTrue(created)

        with patch.object(
            AIAnalysis.objects,
            "select_for_update",
            wraps=AIAnalysis.objects.select_for_update,
        ) as select_for_update:
            transitioned = _transition_analysis_running(analysis.pk)

        select_for_update.assert_called_once_with(of=("self",))
        self.assertEqual(transitioned.status, AIAnalysis.Status.RUNNING)

    def test_schema_rejects_missing_extra_wrong_and_invalid_nested_values(self):
        response = DeterministicFakeAIProvider().analyze(
            input_snapshot={
                "opportunity_id": str(self.opportunity.pk),
                "parcel": {},
            },
            model_name="fake",
            prompt_version="v1",
            schema_version="v1",
            timeout_seconds=5,
        )
        valid = response.result
        validate_ai_result(valid)

        invalid_results = []
        missing = deepcopy(valid)
        missing.pop("risks")
        invalid_results.append(missing)
        extra = deepcopy(valid)
        extra["citation"] = "not in schema"
        invalid_results.append(extra)
        bad_verdict = deepcopy(valid)
        bad_verdict["verdict"] = "maybe"
        invalid_results.append(bad_verdict)
        unhashable_verdict = deepcopy(valid)
        unhashable_verdict["verdict"] = ["proceed"]
        invalid_results.append(unhashable_verdict)
        bad_yield = deepcopy(valid)
        bad_yield["estimated_yield"]["minimum_units"] = 5
        bad_yield["estimated_yield"]["maximum_units"] = 4
        invalid_results.append(bad_yield)
        bad_notice = deepcopy(valid)
        bad_notice["verification_notice"] = "Verified."
        invalid_results.append(bad_notice)
        unhashable_severity = deepcopy(valid)
        unhashable_severity["risks"][0]["severity"] = {"level": "high"}
        invalid_results.append(unhashable_severity)
        missing_gap = deepcopy(valid)
        missing_gap["unknown_information"] = ["Zoning is unknown."]
        invalid_results.append(missing_gap)

        for invalid in invalid_results:
            with self.subTest(invalid=invalid):
                with self.assertRaises(AIProviderInvalidOutputError):
                    validate_ai_result(invalid)

    def test_provider_error_classes_map_to_safe_bounded_job_failures(self):
        cases = [
            (
                "core.tests.test_ai_analysis_core.TimeoutProvider",
                "provider_timeout",
                3,
                2,
            ),
            (
                "core.tests.test_ai_analysis_core.RateLimitProvider",
                "provider_rate_limited",
                3,
                2,
            ),
            (
                "core.tests.test_ai_analysis_core.UnavailableProvider",
                "provider_unavailable",
                3,
                2,
            ),
            (
                "core.tests.test_ai_analysis_core.RefusalProvider",
                "provider_refusal",
                1,
                0,
            ),
            (
                "core.tests.test_ai_analysis_core.InvalidOutputProvider",
                "invalid_provider_output",
                1,
                0,
            ),
            (
                "core.tests.test_ai_analysis_core.GenericFailureProvider",
                "provider_error",
                1,
                0,
            ),
        ]
        for index, (provider, code, attempts, retries) in enumerate(cases):
            with self.subTest(provider=provider):
                analysis, _ = self.create_analysis(
                    key=f"provider-error-{index}",
                    provider=provider,
                )
                result = self.execute(analysis, provider=provider)
                self.assertTrue(result.failed())
                analysis.refresh_from_db()
                analysis.job.refresh_from_db()
                self.assertEqual(analysis.status, AIAnalysis.Status.FAILED)
                self.assertEqual(analysis.safe_error_code, code)
                self.assertEqual(analysis.job.attempts, attempts)
                self.assertEqual(
                    self.events(analysis).count("ai_analysis.retry"),
                    retries,
                )
                self.assertNotIn("Traceback", analysis.safe_error_message)

    def test_idempotency_versions_and_snapshot_are_immutable(self):
        first, created = self.create_analysis(key="stable-key")
        self.assertTrue(created)
        replay, created = self.create_analysis(key="stable-key")
        self.assertFalse(created)
        self.assertEqual(replay.pk, first.pk)
        self.assertEqual(AIAnalysis.objects.count(), 1)
        self.assertEqual(Job.objects.filter(job_type=Job.Type.AI_ANALYSIS).count(), 1)

        self.opportunity.description = "Materially changed"
        self.opportunity.save(update_fields=["description", "updated_at"])
        with self.assertRaises(AIAnalysisConflict):
            self.create_analysis(key="stable-key")
        second, created = self.create_analysis(
            key="second-version",
            source_analysis=first,
        )
        self.assertTrue(created)
        self.assertEqual(second.version, 2)
        self.assertEqual(second.source_analysis, first)
        self.assertNotEqual(second.input_hash, first.input_hash)

        second.input_snapshot["opportunity"]["name"] = "Mutated"
        with self.assertRaises(ValidationError):
            second.save()
        with self.assertRaises(ValidationError):
            second.delete()

    def test_completed_result_is_immutable_and_current_hash_is_testable(self):
        analysis, _ = self.create_analysis()
        self.execute(analysis)
        analysis.refresh_from_db()
        self.assertTrue(ai_analysis_matches_current_inputs(analysis))

        original_result = deepcopy(analysis.result)
        analysis.result["verdict"] = "proceed"
        with self.assertRaises(ValidationError):
            analysis.save()
        analysis.refresh_from_db()
        self.assertEqual(analysis.result, original_result)

        parcel = self.opportunity.parcel
        parcel.notes = "Changed after completion."
        parcel.save(update_fields=["notes", "updated_at"])
        self.assertFalse(ai_analysis_matches_current_inputs(analysis))

    def test_changed_input_while_provider_runs_does_not_select_completion(self):
        provider = "core.tests.test_ai_analysis_core.ParcelChangingProvider"
        analysis, _ = self.create_analysis(
            provider=provider,
            key="changed-during-run",
        )
        result = self.execute(analysis, provider=provider)
        self.assertTrue(result.successful(), result.result)
        analysis.refresh_from_db()
        self.opportunity.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.COMPLETED)
        self.assertIsNone(self.opportunity.selected_ai_analysis_id)
        event = AuditEvent.objects.get(
            object_id=str(analysis.pk),
            event_type="ai_analysis.completed",
        )
        self.assertFalse(event.metadata["selected"])

    def test_failed_rerun_never_replaces_last_valid_analysis(self):
        valid, _ = self.create_analysis(key="valid")
        self.execute(valid)
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.selected_ai_analysis_id, valid.pk)

        provider = "core.tests.test_ai_analysis_core.RefusalProvider"
        failed, _ = self.create_analysis(
            key="failed-rerun",
            provider=provider,
            source_analysis=valid,
        )
        result = self.execute(failed, provider=provider)
        self.assertTrue(result.failed())
        self.opportunity.refresh_from_db()
        failed.refresh_from_db()
        self.assertEqual(failed.status, AIAnalysis.Status.FAILED)
        self.assertEqual(self.opportunity.selected_ai_analysis_id, valid.pk)

    def test_queue_publish_failure_safely_fails_job_and_analysis(self):
        analysis, _ = self.create_analysis(key="publish-failure")
        with patch(
            "core.tasks.execute_job.apply_async",
            side_effect=RuntimeError("redis://secret@private-host/0"),
        ):
            _publish_job(str(analysis.job_id), str(analysis.job.task_id))
        analysis.refresh_from_db()
        analysis.job.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.FAILED)
        self.assertEqual(analysis.job.status, Job.Status.FAILED)
        self.assertEqual(analysis.safe_error_code, "queue_publish_failed")
        self.assertNotIn("private-host", analysis.safe_error_message)
        self.assertIn("ai_analysis.failed", self.events(analysis))

    def test_cancellation_during_provider_prevents_completion_and_selection(self):
        provider = "core.tests.test_ai_analysis_core.CancellingProvider"
        analysis, _ = self.create_analysis(
            key="cancel-mid-run",
            provider=provider,
        )
        result = self.execute(analysis, provider=provider)
        self.assertTrue(result.successful(), result.result)
        analysis.refresh_from_db()
        analysis.job.refresh_from_db()
        self.opportunity.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.CANCELLED)
        self.assertEqual(analysis.job.status, Job.Status.CANCELLED)
        self.assertIsNone(analysis.result)
        self.assertIsNone(self.opportunity.selected_ai_analysis_id)
        self.assertNotIn("ai_analysis.completed", self.events(analysis))

    @override_settings(
        AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD=Decimal("2.000000"),
        AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD=Decimal("4.000000"),
        AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD=Decimal("0.500000"),
    )
    def test_decimal_usage_cost_is_authoritative_and_reported(self):
        analysis, _ = self.create_analysis(key="costed")
        self.execute(analysis)
        analysis.refresh_from_db()
        expected = (
            Decimal("0.500000")
            + Decimal(analysis.usage["input_tokens"])
            * Decimal("2")
            / Decimal("1000000")
            + Decimal(analysis.usage["output_tokens"])
            * Decimal("4")
            / Decimal("1000000")
        ).quantize(Decimal("0.000001"))
        self.assertEqual(analysis.estimated_cost_usd, expected)
        usage = ai_usage_summary(organization=self.organization)
        self.assertEqual(
            Decimal(usage["estimated_cost_usd"]),
            expected,
        )

    @override_settings(
        AI_ANALYSIS_MONTHLY_RUN_LIMIT=1,
        AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD=Decimal("0"),
    )
    def test_monthly_run_limit_blocks_new_version(self):
        self.create_analysis(key="first")
        with self.assertRaises(AIAnalysisLimitExceeded) as raised:
            self.create_analysis(key="second")
        self.assertEqual(
            raised.exception.code,
            "monthly_analysis_limit_reached",
        )

    @override_settings(
        AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD=Decimal("4.000000"),
        AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD=Decimal("5.000000"),
    )
    def test_estimated_cost_limit_blocks_before_job_creation(self):
        with self.assertRaises(AIAnalysisLimitExceeded) as raised:
            self.create_analysis(key="over-cost")
        self.assertEqual(
            raised.exception.code,
            "monthly_analysis_cost_limit_reached",
        )
        self.assertFalse(AIAnalysis.objects.exists())
        self.assertFalse(Job.objects.filter(job_type=Job.Type.AI_ANALYSIS).exists())

    @override_settings(
        AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD=Decimal("0.000001"),
        AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD=Decimal("0.000000"),
        AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD=Decimal("1000000"),
        AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD=Decimal("1000000"),
    )
    def test_actual_cost_over_monthly_cap_is_persisted_then_fails_safely(self):
        analysis, created = self.create_analysis(key="actual-over-cost")
        self.assertTrue(created)

        result = self.execute(analysis)
        self.assertTrue(result.failed())
        analysis.refresh_from_db()
        analysis.job.refresh_from_db()
        self.opportunity.refresh_from_db()

        self.assertEqual(analysis.status, AIAnalysis.Status.FAILED)
        self.assertEqual(
            analysis.safe_error_code,
            "monthly_analysis_cost_limit_reached",
        )
        self.assertEqual(
            analysis.safe_error_message,
            "This workspace has reached its monthly AI analysis cost limit.",
        )
        self.assertEqual(analysis.job.status, Job.Status.FAILED)
        self.assertEqual(
            analysis.job.safe_error_code,
            "monthly_analysis_cost_limit_reached",
        )
        self.assertGreater(analysis.usage["input_tokens"], 0)
        self.assertGreater(analysis.usage["output_tokens"], 0)
        self.assertEqual(
            analysis.usage["total_tokens"],
            analysis.usage["input_tokens"] + analysis.usage["output_tokens"],
        )
        self.assertGreater(
            analysis.estimated_cost_usd,
            Decimal("0.000001"),
        )
        self.assertIsNone(analysis.result)
        self.assertIsNone(self.opportunity.selected_ai_analysis_id)
        self.assertEqual(analysis.job.attempts, 1)
        self.assertIn("ai_analysis.failed", self.events(analysis))

        summary = ai_usage_summary(organization=self.organization)
        self.assertEqual(
            Decimal(summary["estimated_cost_usd"]),
            analysis.estimated_cost_usd,
        )

    def test_job_retention_cleanup_sets_analysis_job_null_and_preserves_analysis(self):
        analysis, _ = self.create_analysis(key="cleanup")
        self.execute(analysis)
        analysis.refresh_from_db()
        job_id = analysis.job_id
        audit_count = AuditEvent.objects.filter(
            object_id=str(analysis.pk)
        ).count()
        Job.objects.filter(pk=job_id).update(
            expires_at=timezone.now() - timedelta(days=1)
        )
        with patch("core.tasks.current_app.backend.cleanup"):
            cleanup_expired_jobs.apply(throw=False)
        analysis.refresh_from_db()
        self.assertIsNone(analysis.job_id)
        self.assertFalse(Job.objects.filter(pk=job_id).exists())
        self.assertEqual(
            AuditEvent.objects.filter(object_id=str(analysis.pk)).count(),
            audit_count,
        )
        with self.assertRaises(ProtectedError):
            self.opportunity.delete()
