from celery import current_app, shared_task
from django.conf import settings
from django.utils import timezone

from .ai_services import execute_ai_analysis_job
from .collaboration_services import (
    execute_notification_email_job,
    process_due_task_reminders,
)
from .document_services import execute_document_scan_job
from .job_services import (
    NonRetryableJobError,
    RetryableJobError,
    begin_job_attempt,
    complete_job,
    fail_job,
    retry_countdown,
    retry_job,
    update_job_progress,
)
from .models import Job


def placeholder_transactional_email(job):
    update_job_progress(job.pk, 100)


def execute_transactional_email(job):
    if (
        job.related_resource_type == "notification"
        and job.related_resource_id
    ):
        return execute_notification_email_job(job)
    return placeholder_transactional_email(job)


def placeholder_malware_scanning(job):
    update_job_progress(job.pk, 100)


def execute_malware_scanning(job):
    if (
        job.related_resource_type == "document"
        and job.related_resource_id
    ):
        return execute_document_scan_job(job)
    return placeholder_malware_scanning(job)


def placeholder_pdf_generation(job):
    update_job_progress(job.pk, 100)


def execute_pdf_generation(job):
    if (
        job.related_resource_type == "export"
        and job.related_resource_id
    ):
        from .report_services import execute_export_job

        return execute_export_job(job)
    return placeholder_pdf_generation(job)


def execute_csv_export(job):
    if (
        job.related_resource_type == "export"
        and job.related_resource_id
    ):
        from .report_services import execute_export_job

        return execute_export_job(job)
    raise NonRetryableJobError(
        "invalid_csv_export_job",
        "The CSV export job is invalid.",
    )


JOB_HANDLERS = {
    Job.Type.AI_ANALYSIS: execute_ai_analysis_job,
    Job.Type.TRANSACTIONAL_EMAIL: execute_transactional_email,
    Job.Type.MALWARE_SCANNING: execute_malware_scanning,
    Job.Type.PDF_GENERATION: execute_pdf_generation,
    Job.Type.CSV_EXPORT: execute_csv_export,
}


@shared_task(
    bind=True,
    name="core.execute_job",
    acks_late=True,
)
def execute_job(self, job_id):
    job = begin_job_attempt(job_id)
    if job is None:
        return {"job_id": str(job_id), "status": "ignored"}

    handler = JOB_HANDLERS.get(job.job_type)
    if handler is None:
        error = NonRetryableJobError(
            "unsupported_job_type",
            "The requested job type is not supported.",
        )
        fail_job(
            job.pk,
            code=error.code,
            message=error.safe_message,
        )
        raise error

    try:
        handler(job)
    except RetryableJobError as error:
        job, should_retry = retry_job(
            job.pk,
            code=error.code,
            message=error.safe_message,
        )
        if should_retry:
            raise self.retry(
                exc=error,
                countdown=retry_countdown(job.attempts),
                max_retries=max(
                    settings.BACKGROUND_JOB_MAX_ATTEMPTS - 1,
                    0,
                ),
            )
        raise error
    except NonRetryableJobError as error:
        fail_job(
            job.pk,
            code=error.code,
            message=error.safe_message,
        )
        raise
    except Exception:
        error = NonRetryableJobError(
            "unexpected_job_error",
            "The job could not be completed.",
        )
        fail_job(
            job.pk,
            code=error.code,
            message=error.safe_message,
        )
        raise error from None

    completed_job = complete_job(job.pk)
    return {
        "job_id": str(completed_job.pk),
        "status": completed_job.status,
    }


@shared_task(name="core.cleanup_expired_jobs")
def cleanup_expired_jobs():
    current_app.backend.cleanup()
    expired_ids = list(
        Job.objects.filter(
            status__in=[
                Job.Status.COMPLETED,
                Job.Status.FAILED,
                Job.Status.CANCELLED,
            ],
            expires_at__lte=timezone.now(),
        )
        .order_by("expires_at")
        .values_list("pk", flat=True)[: settings.BACKGROUND_JOB_CLEANUP_BATCH_SIZE]
    )
    if expired_ids:
        Job.objects.filter(pk__in=expired_ids).delete()
    return {
        "status": "completed",
        "expired_jobs_deleted": len(expired_ids),
    }


@shared_task(name="core.process_task_reminders")
def process_task_reminders():
    return process_due_task_reminders()


@shared_task(name="core.cleanup_expired_exports")
def cleanup_expired_exports():
    from .report_services import cleanup_expired_export_artifacts

    return cleanup_expired_export_artifacts()
