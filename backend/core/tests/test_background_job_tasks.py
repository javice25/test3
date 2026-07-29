from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from core.job_services import (
    NonRetryableJobError,
    RetryableJobError,
    _publish_job,
    _revoke_job,
    begin_job_attempt,
    cancel_job,
    create_job,
    fail_job,
    update_job_progress,
)
from core.models import AuditEvent, Job, Membership
from core.tasks import JOB_HANDLERS, cleanup_expired_jobs, execute_job

from .helpers import verified_user, workspace_for


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=False,
    CELERY_TASK_STORE_EAGER_RESULT=True,
    CELERY_BROKER_URL="memory://",
    CELERY_RESULT_BACKEND="cache+memory://",
    BACKGROUND_JOB_MAX_ATTEMPTS=3,
    BACKGROUND_JOB_RETRY_BACKOFF_SECONDS=1,
    BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS=2,
    BACKGROUND_JOB_RETENTION_DAYS=30,
)
class BackgroundJobTaskTests(TestCase):
    def setUp(self):
        self.owner = verified_user("jobs-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Northstar Development",
        )
        self.viewer = verified_user("jobs-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )

    def make_job(
        self,
        *,
        job_type=Job.Type.AI_ANALYSIS,
        key=None,
        actor=None,
    ):
        job, created = create_job(
            organization=self.organization,
            actor=actor or self.owner,
            job_type=job_type,
            idempotency_key=key or f"{job_type}-{Job.objects.count()}",
            enqueue=False,
        )
        self.assertTrue(created)
        return job

    def event_types(self, job):
        return list(
            AuditEvent.objects.filter(
                organization=self.organization,
                object_id=str(job.pk),
            )
            .order_by("occurred_at")
            .values_list("event_type", flat=True)
        )

    def test_all_placeholder_types_complete_without_external_side_effects(self):
        placeholder_types = [
            Job.Type.TRANSACTIONAL_EMAIL,
            Job.Type.MALWARE_SCANNING,
            Job.Type.PDF_GENERATION,
        ]
        for job_type in placeholder_types:
            with self.subTest(job_type=job_type):
                job = self.make_job(job_type=job_type)
                result = execute_job.apply(args=[str(job.pk)], throw=False)
                self.assertTrue(result.successful(), result.result)

                job.refresh_from_db()
                self.assertEqual(job.status, Job.Status.COMPLETED)
                self.assertEqual(job.attempts, 1)
                self.assertEqual(job.progress, 100)
                self.assertIsNotNone(job.started_at)
                self.assertIsNotNone(job.completed_at)
                self.assertIsNotNone(job.expires_at)
                self.assertEqual(job.safe_error_code, "")
                self.assertEqual(job.safe_error_message, "")
                self.assertEqual(
                    self.event_types(job),
                    ["job.created", "job.completed"],
                )

        self.assertEqual(len(mail.outbox), 0)

    def test_csv_export_handler_is_registered_and_fails_closed_without_export(self):
        self.assertEqual(set(JOB_HANDLERS), set(Job.Type.values))
        job = self.make_job(
            job_type=Job.Type.CSV_EXPORT,
            key="invalid-generic-csv-export",
        )

        result = execute_job.apply(args=[str(job.pk)], throw=False)

        self.assertTrue(result.failed())
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.FAILED)
        self.assertEqual(job.attempts, 1)
        self.assertEqual(job.safe_error_code, "invalid_csv_export_job")
        self.assertEqual(
            job.safe_error_message,
            "The CSV export job is invalid.",
        )
        self.assertEqual(
            self.event_types(job),
            ["job.created", "job.failed"],
        )

    def test_execution_is_server_side_and_independent_of_a_browser(self):
        job = self.make_job(
            job_type=Job.Type.TRANSACTIONAL_EMAIL,
            key="browser-independent",
        )

        result = execute_job.apply(args=[str(job.pk)], throw=False)
        self.assertTrue(result.successful(), result.result)

        persisted = Job.objects.get(pk=job.pk)
        self.assertEqual(persisted.status, Job.Status.COMPLETED)
        self.assertEqual(persisted.progress, 100)

    def test_queue_publish_failure_is_stored_safely_and_audited(self):
        job = self.make_job(key="publisher-failure")
        with patch(
            "core.tasks.execute_job.apply_async",
            side_effect=RuntimeError("redis://user:secret@private-host/0"),
        ):
            _publish_job(str(job.pk), str(job.task_id))

        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.FAILED)
        self.assertEqual(job.safe_error_code, "queue_publish_failed")
        self.assertEqual(
            job.safe_error_message,
            "The job could not be added to the queue.",
        )
        self.assertNotIn("private-host", job.safe_error_message)
        self.assertEqual(
            self.event_types(job),
            ["job.created", "job.failed"],
        )

    def test_running_state_and_progress_are_bounded_and_monotonic(self):
        job = self.make_job(key="progress")
        running = begin_job_attempt(job.pk)
        self.assertEqual(running.status, Job.Status.RUNNING)
        self.assertEqual(running.attempts, 1)
        self.assertEqual(running.progress, 1)

        update_job_progress(job.pk, 60)
        update_job_progress(job.pk, 25)
        job.refresh_from_db()
        self.assertEqual(job.progress, 60)

        for invalid in [-1, 101, "invalid"]:
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValidationError):
                    update_job_progress(job.pk, invalid)

    def test_retryable_failure_retries_then_completes(self):
        job = self.make_job(key="retry-then-complete")
        calls = []

        def succeeds_on_second_attempt(running_job):
            calls.append(running_job.attempts)
            if len(calls) == 1:
                raise RetryableJobError(
                    "provider_temporarily_unavailable",
                    "The provider is temporarily unavailable.",
                )
            update_job_progress(running_job.pk, 80)

        with patch.dict(
            JOB_HANDLERS,
            {Job.Type.AI_ANALYSIS: succeeds_on_second_attempt},
        ):
            result = execute_job.apply(args=[str(job.pk)], throw=False)

        self.assertTrue(result.successful(), result.result)
        job.refresh_from_db()
        self.assertEqual(calls, [1, 2])
        self.assertEqual(job.status, Job.Status.COMPLETED)
        self.assertEqual(job.attempts, 2)
        self.assertEqual(job.progress, 100)
        self.assertEqual(
            self.event_types(job),
            ["job.created", "job.retry", "job.completed"],
        )

    def test_retryable_failure_stops_at_the_bounded_attempt_limit(self):
        job = self.make_job(key="retry-exhaustion")
        calls = []

        def always_retry(running_job):
            calls.append(running_job.attempts)
            raise RetryableJobError(
                "upstream_timeout",
                "The upstream service timed out.",
            )

        with patch.dict(
            JOB_HANDLERS,
            {Job.Type.AI_ANALYSIS: always_retry},
        ):
            result = execute_job.apply(args=[str(job.pk)], throw=False)

        self.assertTrue(result.failed())
        job.refresh_from_db()
        self.assertEqual(calls, [1, 2, 3])
        self.assertEqual(job.attempts, 3)
        self.assertEqual(job.status, Job.Status.FAILED)
        self.assertEqual(job.safe_error_code, "upstream_timeout")
        self.assertEqual(
            self.event_types(job),
            [
                "job.created",
                "job.retry",
                "job.retry",
                "job.failed",
            ],
        )

    def test_nonretryable_and_unexpected_failures_are_safe(self):
        cases = [
            (
                "nonretryable",
                NonRetryableJobError(
                    "request_rejected",
                    "The request was rejected.",
                ),
                "request_rejected",
                "The request was rejected.",
            ),
            (
                "unexpected",
                RuntimeError("secret-provider-token=do-not-expose"),
                "unexpected_job_error",
                "The job could not be completed.",
            ),
        ]
        for key, error, expected_code, expected_message in cases:
            with self.subTest(key=key):
                job = self.make_job(key=key)

                def fail(_running_job, raised=error):
                    raise raised

                with patch.dict(
                    JOB_HANDLERS,
                    {Job.Type.AI_ANALYSIS: fail},
                ):
                    result = execute_job.apply(
                        args=[str(job.pk)],
                        throw=False,
                    )

                self.assertTrue(result.failed())
                job.refresh_from_db()
                self.assertEqual(job.status, Job.Status.FAILED)
                self.assertEqual(job.attempts, 1)
                self.assertEqual(job.safe_error_code, expected_code)
                self.assertEqual(job.safe_error_message, expected_message)
                self.assertNotIn("do-not-expose", job.safe_error_message)
                self.assertEqual(
                    self.event_types(job),
                    ["job.created", "job.failed"],
                )

    def test_cancelled_job_is_ignored_and_cannot_complete(self):
        job = self.make_job(key="cancel-before-delivery")
        cancelled = cancel_job(job=job, actor=self.owner)
        self.assertEqual(cancelled.status, Job.Status.CANCELLED)

        result = execute_job.apply(args=[str(job.pk)], throw=False)
        self.assertTrue(result.successful(), result.result)
        self.assertEqual(result.result["status"], "ignored")

        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.CANCELLED)
        self.assertEqual(job.attempts, 0)
        self.assertEqual(
            self.event_types(job),
            ["job.created", "job.cancelled"],
        )

    def test_cancellation_revokes_without_terminating_a_worker_process(self):
        task_id = "e5f80b80-1cb2-44b3-b278-cb38c3d224ab"
        with patch("core.job_services.current_app.control.revoke") as revoke:
            _revoke_job(task_id)
        revoke.assert_called_once_with(task_id, terminate=False)

    def test_cancellation_during_handler_wins_over_late_completion(self):
        job = self.make_job(key="cancel-during-handler")

        def cancel_while_running(running_job):
            cancel_job(job=running_job, actor=self.owner)
            update_job_progress(running_job.pk, 100)

        with patch.dict(
            JOB_HANDLERS,
            {Job.Type.AI_ANALYSIS: cancel_while_running},
        ):
            result = execute_job.apply(args=[str(job.pk)], throw=False)

        self.assertTrue(result.successful(), result.result)
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.CANCELLED)
        self.assertEqual(job.attempts, 1)
        self.assertNotEqual(job.progress, 100)
        self.assertIsNone(job.completed_at)
        self.assertEqual(
            self.event_types(job),
            ["job.created", "job.cancelled"],
        )

    def test_duplicate_delivery_of_a_running_job_does_not_run_twice(self):
        job = self.make_job(key="duplicate-running-delivery")
        first_attempt = begin_job_attempt(job.pk)
        self.assertEqual(first_attempt.status, Job.Status.RUNNING)

        handler_calls = []

        def handler(_job):
            handler_calls.append("called")

        with patch.dict(
            JOB_HANDLERS,
            {Job.Type.AI_ANALYSIS: handler},
        ):
            result = execute_job.apply(args=[str(job.pk)], throw=False)

        self.assertTrue(result.successful(), result.result)
        job.refresh_from_db()
        self.assertEqual(handler_calls, [])
        self.assertEqual(job.status, Job.Status.RUNNING)
        self.assertEqual(job.attempts, 1)

    def test_viewer_cannot_create_or_cancel_through_services(self):
        with self.assertRaises(PermissionDenied):
            create_job(
                organization=self.organization,
                actor=self.viewer,
                job_type=Job.Type.PDF_GENERATION,
                idempotency_key="viewer-service-create",
                enqueue=False,
            )
        job = self.make_job(key="viewer-service-cancel")
        with self.assertRaises(PermissionDenied):
            cancel_job(job=job, actor=self.viewer)
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.QUEUED)

    @override_settings(BACKGROUND_JOB_CLEANUP_BATCH_SIZE=2)
    def test_cleanup_is_bounded_and_preserves_audit_history(self):
        expired_jobs = []
        completed = self.make_job(key="expired-completed")
        execute_job.apply(args=[str(completed.pk)], throw=False)
        expired_jobs.append(completed)

        failed = self.make_job(key="expired-failed")
        begin_job_attempt(failed.pk)
        fail_job(
            failed.pk,
            code="permanent_failure",
            message="The request cannot be processed.",
        )
        expired_jobs.append(failed)

        cancelled = self.make_job(key="expired-cancelled")
        cancel_job(job=cancelled, actor=self.owner)
        expired_jobs.append(cancelled)

        for job in expired_jobs:
            Job.objects.filter(pk=job.pk).update(
                expires_at=timezone.now() - timedelta(days=1)
            )

        future = self.make_job(key="future-terminal")
        execute_job.apply(args=[str(future.pk)], throw=False)
        queued = self.make_job(key="expired-but-queued")
        Job.objects.filter(pk=queued.pk).update(
            expires_at=timezone.now() - timedelta(days=1)
        )
        expired_ids = {str(job.pk) for job in expired_jobs}

        with patch("core.tasks.current_app.backend.cleanup") as backend_cleanup:
            result = cleanup_expired_jobs.apply(throw=False)

        self.assertTrue(result.successful(), result.result)
        self.assertEqual(result.result["expired_jobs_deleted"], 2)
        backend_cleanup.assert_called_once_with()
        self.assertEqual(
            Job.objects.filter(pk__in=[job.pk for job in expired_jobs]).count(),
            1,
        )
        self.assertTrue(Job.objects.filter(pk=future.pk).exists())
        self.assertTrue(Job.objects.filter(pk=queued.pk).exists())
        self.assertTrue(
            expired_ids.issubset(
                set(
                    AuditEvent.objects.filter(
                        object_id__in=expired_ids,
                    ).values_list("object_id", flat=True)
                )
            )
        )
