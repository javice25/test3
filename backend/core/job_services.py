import hashlib
import json
import re
from datetime import timedelta

from celery import current_app
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from .models import Job, Membership
from .services import record_audit

SAFE_ERROR_CODE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,99}$")
JOB_CREATOR_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.TEAM_MEMBER,
}
TERMINAL_JOB_STATUSES = {
    Job.Status.COMPLETED,
    Job.Status.FAILED,
    Job.Status.CANCELLED,
}


class JobConflict(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


class IdempotencyConflict(JobConflict):
    def __init__(self):
        super().__init__(
            "idempotency_conflict",
            "This idempotency key was already used for a different job request.",
        )


class JobStateConflict(JobConflict):
    pass


class JobExecutionError(Exception):
    def __init__(self, code, message):
        self.code = normalize_error_code(code)
        self.safe_message = normalize_error_message(message)
        super().__init__(self.safe_message)


class RetryableJobError(JobExecutionError):
    pass


class NonRetryableJobError(JobExecutionError):
    pass


def normalize_error_code(code):
    normalized = str(code or "").strip().lower()
    if not SAFE_ERROR_CODE_PATTERN.fullmatch(normalized):
        return "job_error"
    return normalized


def normalize_error_message(message):
    normalized = " ".join(str(message or "").split())
    return (normalized or "The job could not be completed.")[:500]


def _normalized_text(value, *, field, max_length, required=False):
    normalized = str(value or "").strip()
    if required and not normalized:
        raise ValidationError({field: "This field is required."})
    if len(normalized) > max_length:
        raise ValidationError(
            {field: f"Ensure this value has at most {max_length} characters."}
        )
    return normalized


def _job_request_fingerprint(
    *,
    job_type,
    related_resource_type,
    related_resource_id,
):
    request_identity = {
        "job_type": job_type,
        "related_resource_id": related_resource_id,
        "related_resource_type": related_resource_type,
        "version": 1,
    }
    encoded = json.dumps(
        request_identity,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def ensure_job_creator_role(*, organization, actor):
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Authentication is required.")
    permitted = Membership.objects.filter(
        organization=organization,
        user=actor,
        role__in=JOB_CREATOR_ROLES,
    ).exists()
    if not permitted:
        raise PermissionDenied(
            "Your workspace role cannot create or cancel background jobs."
        )


def _publish_job(job_id, task_id):
    from .tasks import execute_job

    try:
        execute_job.apply_async(args=[job_id], task_id=task_id)
    except Exception:
        try:
            fail_job(
                job_id,
                code="queue_publish_failed",
                message="The job could not be added to the queue.",
                actor=None,
            )
        except Job.DoesNotExist:
            pass


def enqueue_job(job):
    transaction.on_commit(
        lambda: _publish_job(str(job.pk), str(job.task_id))
    )


def create_job(
    *,
    organization,
    actor,
    job_type,
    idempotency_key,
    related_resource_type="",
    related_resource_id="",
    enqueue=True,
):
    ensure_job_creator_role(organization=organization, actor=actor)
    if job_type not in Job.Type.values:
        raise ValidationError({"job_type": "Select a valid job type."})
    normalized_key = _normalized_text(
        idempotency_key,
        field="idempotency_key",
        max_length=255,
        required=True,
    )
    normalized_resource_type = _normalized_text(
        related_resource_type,
        field="related_resource_type",
        max_length=100,
    )
    normalized_resource_id = _normalized_text(
        related_resource_id,
        field="related_resource_id",
        max_length=100,
    )
    if bool(normalized_resource_type) != bool(normalized_resource_id):
        raise ValidationError(
            {
                "related_resource": (
                    "Resource type and resource ID must be supplied together."
                )
            }
        )
    if (
        job_type == Job.Type.TRANSACTIONAL_EMAIL
        and normalized_resource_type == "notification"
    ):
        raise ValidationError(
            {
                "related_resource_type": (
                    "Notification email jobs are created only by the "
                    "notification service."
                )
            }
        )
    fingerprint = _job_request_fingerprint(
        job_type=job_type,
        related_resource_type=normalized_resource_type,
        related_resource_id=normalized_resource_id,
    )

    with transaction.atomic():
        job, created = Job.objects.get_or_create(
            organization=organization,
            idempotency_key=normalized_key,
            defaults={
                "job_type": job_type,
                "status": Job.Status.QUEUED,
                "created_by": actor,
                "request_fingerprint": fingerprint,
                "related_resource_type": normalized_resource_type,
                "related_resource_id": normalized_resource_id,
            },
        )
        if not created and job.request_fingerprint != fingerprint:
            raise IdempotencyConflict()
        if created:
            record_audit(
                organization=organization,
                actor=actor,
                event_type="job.created",
                target=job,
                description=f"{job.get_job_type_display()} job created.",
                metadata={
                    "job_type": job.job_type,
                    "status": job.status,
                    "related_resource_type": job.related_resource_type,
                    "related_resource_id": job.related_resource_id,
                },
            )
            if enqueue:
                enqueue_job(job)
    job.refresh_from_db()
    return job, created


def create_system_transactional_email_job(
    *,
    organization,
    recipient,
    idempotency_key,
    notification_id,
    enqueue=True,
):
    if (
        not recipient
        or not recipient.is_active
        or not Membership.objects.filter(
            organization=organization,
            user=recipient,
        ).exists()
    ):
        raise ValidationError(
            "A system email job requires an active workspace recipient."
        )
    normalized_key = _normalized_text(
        idempotency_key,
        field="idempotency_key",
        max_length=255,
        required=True,
    )
    normalized_notification_id = _normalized_text(
        notification_id,
        field="notification_id",
        max_length=100,
        required=True,
    )
    fingerprint = _job_request_fingerprint(
        job_type=Job.Type.TRANSACTIONAL_EMAIL,
        related_resource_type="notification",
        related_resource_id=normalized_notification_id,
    )
    with transaction.atomic():
        job, created = Job.objects.get_or_create(
            organization=organization,
            idempotency_key=normalized_key,
            defaults={
                "job_type": Job.Type.TRANSACTIONAL_EMAIL,
                "status": Job.Status.QUEUED,
                "created_by": recipient,
                "request_fingerprint": fingerprint,
                "related_resource_type": "notification",
                "related_resource_id": normalized_notification_id,
            },
        )
        if not created and job.request_fingerprint != fingerprint:
            raise IdempotencyConflict()
        if created:
            record_audit(
                organization=organization,
                actor=None,
                event_type="job.created",
                target=job,
                description="Transactional email job created.",
                metadata={
                    "job_type": job.job_type,
                    "status": job.status,
                    "related_resource_type": "notification",
                    "related_resource_id": normalized_notification_id,
                    "system_created": True,
                },
            )
            if enqueue:
                enqueue_job(job)
    job.refresh_from_db()
    return job, created


def begin_job_attempt(job_id):
    with transaction.atomic():
        try:
            job = Job.objects.select_for_update().get(pk=job_id)
        except Job.DoesNotExist:
            return None
        if job.status in TERMINAL_JOB_STATUSES:
            return None
        if job.status == Job.Status.RUNNING:
            return None
        if job.status != Job.Status.QUEUED:
            return None
        if job.attempts >= settings.BACKGROUND_JOB_MAX_ATTEMPTS:
            _fail_locked_job(
                job,
                code="max_attempts_exceeded",
                message="The job reached its maximum number of attempts.",
                actor=None,
            )
            return None
        job.status = Job.Status.RUNNING
        job.attempts += 1
        job.started_at = job.started_at or timezone.now()
        job.safe_error_code = ""
        job.safe_error_message = ""
        job.progress = max(job.progress, 1)
        job.save(
            update_fields=[
                "status",
                "attempts",
                "started_at",
                "safe_error_code",
                "safe_error_message",
                "progress",
                "updated_at",
            ]
        )
        return job


def update_job_progress(job_id, progress):
    try:
        normalized_progress = int(progress)
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            {"progress": "Progress must be a whole number."}
        ) from exc
    if not 0 <= normalized_progress <= 100:
        raise ValidationError(
            {"progress": "Progress must be between 0 and 100."}
        )
    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        if job.status != Job.Status.RUNNING:
            return job
        job.progress = max(job.progress, normalized_progress)
        job.save(update_fields=["progress", "updated_at"])
        return job


def complete_job(job_id, *, actor=None):
    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        if job.status in {Job.Status.CANCELLED, Job.Status.COMPLETED}:
            return job
        if job.status != Job.Status.RUNNING:
            raise JobStateConflict(
                "invalid_job_state",
                "Only a running job can be completed.",
            )
        now = timezone.now()
        job.status = Job.Status.COMPLETED
        job.progress = 100
        job.completed_at = now
        job.failed_at = None
        job.safe_error_code = ""
        job.safe_error_message = ""
        job.expires_at = now + timedelta(
            days=settings.BACKGROUND_JOB_RETENTION_DAYS
        )
        job.save(
            update_fields=[
                "status",
                "progress",
                "completed_at",
                "failed_at",
                "safe_error_code",
                "safe_error_message",
                "expires_at",
                "updated_at",
            ]
        )
        record_audit(
            organization=job.organization,
            actor=actor,
            event_type="job.completed",
            target=job,
            description=f"{job.get_job_type_display()} job completed.",
            metadata={
                "attempts": job.attempts,
                "job_type": job.job_type,
            },
        )
        return job


def _sync_ai_job_failure(job):
    if job.job_type != Job.Type.AI_ANALYSIS:
        return
    from .ai_services import fail_ai_analysis_for_job

    fail_ai_analysis_for_job(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
    )


def _sync_document_job_failure(job):
    if (
        job.job_type != Job.Type.MALWARE_SCANNING
        or job.related_resource_type != "document"
    ):
        return
    from .document_services import fail_document_scan_for_job

    fail_document_scan_for_job(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
    )


def _sync_notification_email_failure(job):
    if (
        job.job_type != Job.Type.TRANSACTIONAL_EMAIL
        or job.related_resource_type != "notification"
    ):
        return
    from .collaboration_services import fail_notification_email_for_job

    fail_notification_email_for_job(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
    )


def _sync_export_job_failure(job):
    if (
        job.job_type
        not in {
            Job.Type.PDF_GENERATION,
            Job.Type.CSV_EXPORT,
        }
        or job.related_resource_type != "export"
    ):
        return
    from .report_services import fail_export_for_job

    fail_export_for_job(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
    )


def _sync_ai_job_retry(job):
    if job.job_type != Job.Type.AI_ANALYSIS:
        return
    from .ai_services import sync_ai_analysis_retry

    sync_ai_analysis_retry(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
        will_retry=True,
    )


def _sync_document_job_retry(job):
    if (
        job.job_type != Job.Type.MALWARE_SCANNING
        or job.related_resource_type != "document"
    ):
        return
    from .document_services import sync_document_scan_retry

    sync_document_scan_retry(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
    )


def _sync_notification_email_retry(job):
    if (
        job.job_type != Job.Type.TRANSACTIONAL_EMAIL
        or job.related_resource_type != "notification"
    ):
        return
    from .collaboration_services import sync_notification_email_retry

    sync_notification_email_retry(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
    )


def _sync_export_job_retry(job):
    if (
        job.job_type
        not in {
            Job.Type.PDF_GENERATION,
            Job.Type.CSV_EXPORT,
        }
        or job.related_resource_type != "export"
    ):
        return
    from .report_services import sync_export_retry

    sync_export_retry(
        job=job,
        code=job.safe_error_code,
        message=job.safe_error_message,
    )


def _sync_ai_job_cancellation(job, actor):
    if job.job_type != Job.Type.AI_ANALYSIS:
        return
    from .ai_services import cancel_ai_analysis_for_job

    cancel_ai_analysis_for_job(job=job, actor=actor)


def _sync_document_job_cancellation(job, actor):
    if (
        job.job_type != Job.Type.MALWARE_SCANNING
        or job.related_resource_type != "document"
    ):
        return
    from .document_services import cancel_document_scan_for_job

    cancel_document_scan_for_job(job=job, actor=actor)


def _sync_notification_email_cancellation(job, actor):
    if (
        job.job_type != Job.Type.TRANSACTIONAL_EMAIL
        or job.related_resource_type != "notification"
    ):
        return
    from .collaboration_services import cancel_notification_email_for_job

    cancel_notification_email_for_job(job=job, actor=actor)


def _sync_export_job_cancellation(job, actor):
    if (
        job.job_type
        not in {
            Job.Type.PDF_GENERATION,
            Job.Type.CSV_EXPORT,
        }
        or job.related_resource_type != "export"
    ):
        return
    from .report_services import cancel_export_for_job

    cancel_export_for_job(job=job, actor=actor)


def _fail_locked_job(job, *, code, message, actor):
    if job.status == Job.Status.CANCELLED:
        return job
    now = timezone.now()
    job.status = Job.Status.FAILED
    job.failed_at = now
    job.safe_error_code = normalize_error_code(code)
    job.safe_error_message = normalize_error_message(message)
    job.expires_at = now + timedelta(
        days=settings.BACKGROUND_JOB_RETENTION_DAYS
    )
    job.save(
        update_fields=[
            "status",
            "failed_at",
            "safe_error_code",
            "safe_error_message",
            "expires_at",
            "updated_at",
        ]
    )
    record_audit(
        organization=job.organization,
        actor=actor,
        event_type="job.failed",
        target=job,
        description=f"{job.get_job_type_display()} job failed.",
        metadata={
            "attempts": job.attempts,
            "error_code": job.safe_error_code,
            "job_type": job.job_type,
        },
    )
    _sync_ai_job_failure(job)
    _sync_document_job_failure(job)
    _sync_notification_email_failure(job)
    _sync_export_job_failure(job)
    return job


def fail_job(job_id, *, code, message, actor=None):
    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        if job.status in {Job.Status.COMPLETED, Job.Status.FAILED}:
            return job
        return _fail_locked_job(
            job,
            code=code,
            message=message,
            actor=actor,
        )


def retry_job(job_id, *, code, message):
    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        if job.status == Job.Status.CANCELLED:
            return job, False
        if job.status != Job.Status.RUNNING:
            raise JobStateConflict(
                "invalid_job_state",
                "Only a running job can be retried.",
            )
        if job.attempts >= settings.BACKGROUND_JOB_MAX_ATTEMPTS:
            return (
                _fail_locked_job(
                    job,
                    code=code,
                    message=message,
                    actor=None,
                ),
                False,
            )
        job.status = Job.Status.QUEUED
        job.safe_error_code = normalize_error_code(code)
        job.safe_error_message = normalize_error_message(message)
        job.save(
            update_fields=[
                "status",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=job.organization,
            actor=None,
            event_type="job.retry",
            target=job,
            description=f"{job.get_job_type_display()} job queued for retry.",
            metadata={
                "attempt": job.attempts,
                "error_code": job.safe_error_code,
                "job_type": job.job_type,
                "max_attempts": settings.BACKGROUND_JOB_MAX_ATTEMPTS,
            },
        )
        _sync_ai_job_retry(job)
        _sync_document_job_retry(job)
        _sync_notification_email_retry(job)
        _sync_export_job_retry(job)
        return job, True


def retry_countdown(attempt):
    exponent = max(int(attempt) - 1, 0)
    delay = settings.BACKGROUND_JOB_RETRY_BACKOFF_SECONDS * (2**exponent)
    return min(delay, settings.BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS)


def _revoke_job(task_id):
    try:
        current_app.control.revoke(task_id, terminate=False)
    except Exception:
        pass


def cancel_job(*, job, actor):
    ensure_job_creator_role(organization=job.organization, actor=actor)
    with transaction.atomic():
        locked_job = Job.objects.select_for_update().get(pk=job.pk)
        if locked_job.status == Job.Status.CANCELLED:
            return locked_job
        if locked_job.status in {Job.Status.COMPLETED, Job.Status.FAILED}:
            raise JobStateConflict(
                "job_not_cancellable",
                "Completed or failed jobs cannot be cancelled.",
            )
        now = timezone.now()
        locked_job.status = Job.Status.CANCELLED
        locked_job.cancelled_at = now
        locked_job.expires_at = now + timedelta(
            days=settings.BACKGROUND_JOB_RETENTION_DAYS
        )
        locked_job.save(
            update_fields=[
                "status",
                "cancelled_at",
                "expires_at",
                "updated_at",
            ]
        )
        record_audit(
            organization=locked_job.organization,
            actor=actor,
            event_type="job.cancelled",
            target=locked_job,
            description=f"{locked_job.get_job_type_display()} job cancelled.",
            metadata={
                "attempts": locked_job.attempts,
                "job_type": locked_job.job_type,
            },
        )
        _sync_ai_job_cancellation(locked_job, actor)
        _sync_document_job_cancellation(locked_job, actor)
        _sync_notification_email_cancellation(locked_job, actor)
        _sync_export_job_cancellation(locked_job, actor)
        transaction.on_commit(
            lambda: _revoke_job(str(locked_job.task_id))
        )
        return locked_job


def queue_health(*, organization=None, timeout=None):
    timeout = timeout or settings.BACKGROUND_JOB_HEALTH_TIMEOUT_SECONDS
    response = {
        "status": "unavailable",
        "broker_reachable": False,
        "worker_count": 0,
        "queue_configured": bool(settings.CELERY_BROKER_URL),
        "queue": settings.CELERY_TASK_DEFAULT_QUEUE,
        "eager": bool(getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False)),
    }
    if organization is not None:
        counts = {
            status: count
            for status, count in Job.objects.filter(
                organization=organization
            )
            .values_list("status")
            .annotate(count=Count("id"))
        }
        response["jobs"] = {
            status: counts.get(status, 0) for status in Job.Status.values
        }
    try:
        with current_app.connection_for_read() as connection:
            connection.ensure_connection(max_retries=0)
        response["broker_reachable"] = True
    except Exception:
        return response

    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        response["status"] = "healthy"
        return response
    try:
        replies = current_app.control.inspect(timeout=timeout).ping() or {}
    except Exception:
        replies = {}
    response["worker_count"] = len(replies)
    response["status"] = "healthy" if replies else "degraded"
    return response
