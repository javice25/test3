import hashlib
import io
import secrets
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from .documents.scanners import (
    MalwareScanResult,
    MalwareScanner,
    MalwareScannerError,
    NonRetryableMalwareScannerError,
    RetryableMalwareScannerError,
)
from .documents.storage import (
    DocumentStorageError,
    DocumentStorageNotFound,
    PrivateStorageAdapter,
)
from .documents.validation import validate_document_upload
from .job_services import (
    NonRetryableJobError,
    RetryableJobError,
    create_job,
    enqueue_job,
    normalize_error_code,
    normalize_error_message,
    update_job_progress,
)
from .models import Document, Job, Membership, Organization
from .services import record_audit

DOCUMENT_MUTATOR_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.TEAM_MEMBER,
}


class DocumentConflict(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class DocumentDownload:
    stream: io.BytesIO
    filename: str
    content_type: str
    size_bytes: int


def _membership_for(*, organization, actor):
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Authentication is required.")
    try:
        return Membership.objects.get(
            organization=organization,
            user=actor,
        )
    except Membership.DoesNotExist as exc:
        raise PermissionDenied(
            "You do not have access to this workspace."
        ) from exc


def ensure_document_mutator(*, organization, actor):
    membership = _membership_for(
        organization=organization,
        actor=actor,
    )
    if membership.role not in DOCUMENT_MUTATOR_ROLES:
        raise PermissionDenied(
            "Your workspace role cannot change documents."
        )
    return membership


def ensure_document_reader(*, organization, actor):
    return _membership_for(
        organization=organization,
        actor=actor,
    )


def get_document_storage():
    try:
        adapter_class = import_string(
            settings.DOCUMENT_STORAGE_ADAPTER_CLASS
        )
        adapter = adapter_class()
    except Exception as exc:
        raise ImproperlyConfigured(
            "DOCUMENT_STORAGE_ADAPTER_CLASS could not be loaded."
        ) from exc
    if not isinstance(adapter, PrivateStorageAdapter):
        raise ImproperlyConfigured(
            "DOCUMENT_STORAGE_ADAPTER_CLASS must implement private storage."
        )
    return adapter


def get_malware_scanner():
    try:
        scanner_class = import_string(
            settings.DOCUMENT_MALWARE_SCANNER_CLASS
        )
        scanner = scanner_class()
    except Exception as exc:
        raise ImproperlyConfigured(
            "DOCUMENT_MALWARE_SCANNER_CLASS could not be loaded."
        ) from exc
    if not isinstance(scanner, MalwareScanner):
        raise ImproperlyConfigured(
            "DOCUMENT_MALWARE_SCANNER_CLASS must implement malware scanning."
        )
    return scanner


def _private_storage_key(organization_id, extension):
    random_name = secrets.token_urlsafe(32)
    return (
        f"organizations/{organization_id}/quarantine/"
        f"{random_name}{extension}"
    )


def _safe_storage_cleanup(storage, storage_key):
    try:
        storage.cleanup_unreferenced(storage_key)
    except DocumentStorageError:
        pass


def _validate_opportunity_and_stage(*, organization, opportunity, stage_record):
    if opportunity.organization_id != organization.pk:
        raise PermissionDenied(
            "The opportunity does not belong to this workspace."
        )
    if stage_record and stage_record.opportunity_id != opportunity.pk:
        raise DocumentConflict(
            "invalid_document_stage",
            "The selected stage does not belong to this opportunity.",
        )


def _new_scan_job(*, organization, actor, document_id):
    job, created = create_job(
        organization=organization,
        actor=actor,
        job_type=Job.Type.MALWARE_SCANNING,
        idempotency_key=f"document-scan:{document_id}",
        related_resource_type="document",
        related_resource_id=str(document_id),
        enqueue=False,
    )
    if not created:
        raise DocumentConflict(
            "document_scan_job_conflict",
            "A scan job already exists for this document.",
        )
    return job


def _store_validated_upload(*, storage, organization, validated):
    storage_key = _private_storage_key(
        organization.pk,
        validated.extension,
    )
    try:
        storage.save(storage_key, validated.content)
    except DocumentStorageError as exc:
        raise DocumentConflict(
            "document_storage_failed",
            "The document could not be stored securely.",
        ) from exc
    except Exception as exc:
        raise DocumentConflict(
            "document_storage_failed",
            "The document could not be stored securely.",
        ) from exc
    return storage_key


def create_document(
    *,
    organization,
    actor,
    opportunity,
    stage_record=None,
    uploaded_file,
    enqueue=True,
):
    ensure_document_mutator(organization=organization, actor=actor)
    _validate_opportunity_and_stage(
        organization=organization,
        opportunity=opportunity,
        stage_record=stage_record,
    )
    validated = validate_document_upload(uploaded_file)
    storage = get_document_storage()
    storage_key = _store_validated_upload(
        storage=storage,
        organization=organization,
        validated=validated,
    )
    document_id = uuid.uuid4()
    try:
        with transaction.atomic():
            locked_organization = Organization.objects.select_for_update().get(
                pk=organization.pk
            )
            scan_job = _new_scan_job(
                organization=locked_organization,
                actor=actor,
                document_id=document_id,
            )
            document = Document.objects.create(
                id=document_id,
                organization=locked_organization,
                opportunity=opportunity,
                stage_record=stage_record,
                version=1,
                original_filename=validated.original_filename,
                extension=validated.extension,
                reported_content_type=validated.reported_content_type,
                detected_content_type=validated.detected_content_type,
                size_bytes=validated.size_bytes,
                sha256=validated.sha256,
                storage_key=storage_key,
                scan_job=scan_job,
                created_by=actor,
            )
            record_audit(
                organization=locked_organization,
                actor=actor,
                event_type="document.uploaded",
                target=document,
                description="Document uploaded into private quarantine.",
                metadata={
                    "document_group_id": str(document.document_group_id),
                    "extension": document.extension,
                    "filename": document.original_filename,
                    "opportunity_id": str(document.opportunity_id),
                    "scan_status": document.scan_status,
                    "size_bytes": document.size_bytes,
                    "stage_record_id": (
                        str(document.stage_record_id)
                        if document.stage_record_id
                        else None
                    ),
                    "version": document.version,
                },
            )
            if enqueue:
                enqueue_job(scan_job)
    except Exception:
        _safe_storage_cleanup(storage, storage_key)
        raise
    return document


def replace_document(
    *,
    document,
    actor,
    uploaded_file,
    stage_record=None,
    enqueue=True,
):
    ensure_document_mutator(
        organization=document.organization,
        actor=actor,
    )
    validated = validate_document_upload(uploaded_file)
    storage = get_document_storage()
    storage_key = _store_validated_upload(
        storage=storage,
        organization=document.organization,
        validated=validated,
    )
    replacement_id = uuid.uuid4()
    try:
        with transaction.atomic():
            locked_organization = Organization.objects.select_for_update().get(
                pk=document.organization_id
            )
            current = (
                Document.objects.select_for_update()
                .select_related("opportunity", "stage_record")
                .get(pk=document.pk)
            )
            if current.archived_at:
                raise DocumentConflict(
                    "document_archived",
                    "Archived document lineages cannot be replaced.",
                )
            if not current.is_current:
                raise DocumentConflict(
                    "document_not_current",
                    "Only the current document version can be replaced.",
                )
            replacement_stage = (
                current.stage_record
                if stage_record is None
                else stage_record
            )
            _validate_opportunity_and_stage(
                organization=locked_organization,
                opportunity=current.opportunity,
                stage_record=replacement_stage,
            )
            scan_job = _new_scan_job(
                organization=locked_organization,
                actor=actor,
                document_id=replacement_id,
            )
            current.is_current = False
            current.save(update_fields=["is_current", "updated_at"])
            replacement = Document.objects.create(
                id=replacement_id,
                organization=locked_organization,
                opportunity=current.opportunity,
                stage_record=replacement_stage,
                document_group_id=current.document_group_id,
                version=current.version + 1,
                replaces=current,
                is_current=True,
                original_filename=validated.original_filename,
                extension=validated.extension,
                reported_content_type=validated.reported_content_type,
                detected_content_type=validated.detected_content_type,
                size_bytes=validated.size_bytes,
                sha256=validated.sha256,
                storage_key=storage_key,
                scan_job=scan_job,
                created_by=actor,
            )
            record_audit(
                organization=locked_organization,
                actor=actor,
                event_type="document.replaced",
                target=current,
                description="A new immutable document version was created.",
                metadata={
                    "document_group_id": str(current.document_group_id),
                    "replacement_id": str(replacement.pk),
                    "replacement_version": replacement.version,
                    "replaced_version": current.version,
                },
            )
            record_audit(
                organization=locked_organization,
                actor=actor,
                event_type="document.uploaded",
                target=replacement,
                description="Replacement document uploaded into private quarantine.",
                metadata={
                    "document_group_id": str(replacement.document_group_id),
                    "extension": replacement.extension,
                    "filename": replacement.original_filename,
                    "opportunity_id": str(replacement.opportunity_id),
                    "replaces_id": str(current.pk),
                    "scan_status": replacement.scan_status,
                    "size_bytes": replacement.size_bytes,
                    "stage_record_id": (
                        str(replacement.stage_record_id)
                        if replacement.stage_record_id
                        else None
                    ),
                    "version": replacement.version,
                },
            )
            if enqueue:
                enqueue_job(scan_job)
    except Exception:
        _safe_storage_cleanup(storage, storage_key)
        raise
    return replacement


def archive_document(*, document, actor):
    ensure_document_mutator(
        organization=document.organization,
        actor=actor,
    )
    with transaction.atomic():
        Organization.objects.select_for_update().get(
            pk=document.organization_id
        )
        versions = list(
            Document.objects.select_for_update()
            .filter(
                organization_id=document.organization_id,
                document_group_id=document.document_group_id,
            )
            .order_by("version")
        )
        if not versions:
            raise DocumentConflict(
                "document_not_found",
                "The document lineage could not be found.",
            )
        if any(version.archived_at for version in versions):
            raise DocumentConflict(
                "document_archived",
                "This document lineage is already archived.",
            )
        archived_at = timezone.now()
        current = None
        for version in versions:
            version.archived_at = archived_at
            version.archived_by = actor
            version.save(
                update_fields=[
                    "archived_at",
                    "archived_by",
                    "updated_at",
                ]
            )
            if version.is_current:
                current = version
        current = current or versions[-1]
        record_audit(
            organization=current.organization,
            actor=actor,
            event_type="document.archived",
            target=current,
            description="Document lineage archived without deleting its versions.",
            metadata={
                "document_group_id": str(current.document_group_id),
                "version_count": len(versions),
            },
        )
        return current


def _read_and_verify_stored_document(document):
    storage = get_document_storage()
    try:
        with storage.open(document.storage_key) as stored:
            content = stored.read(settings.DOCUMENT_MAX_UPLOAD_BYTES + 1)
    except DocumentStorageNotFound as exc:
        raise DocumentConflict(
            "document_storage_missing",
            "The stored document is unavailable.",
        ) from exc
    except DocumentStorageError as exc:
        raise DocumentConflict(
            "document_storage_unavailable",
            "The stored document is unavailable.",
        ) from exc
    except OSError as exc:
        raise DocumentConflict(
            "document_storage_unavailable",
            "The stored document is unavailable.",
        ) from exc
    if (
        len(content) != document.size_bytes
        or len(content) > settings.DOCUMENT_MAX_UPLOAD_BYTES
        or hashlib.sha256(content).hexdigest() != document.sha256
    ):
        raise DocumentConflict(
            "document_integrity_failed",
            "The stored document failed its integrity check.",
        )
    return content


def open_clean_document(*, document, actor):
    ensure_document_reader(
        organization=document.organization,
        actor=actor,
    )
    if document.scan_status != Document.ScanStatus.CLEAN:
        raise DocumentConflict(
            "document_not_clean",
            "Only documents that passed malware scanning can be downloaded.",
        )
    content = _read_and_verify_stored_document(document)
    record_audit(
        organization=document.organization,
        actor=actor,
        event_type="document.downloaded",
        target=document,
        description="Clean document downloaded through protected access.",
        metadata={
            "document_group_id": str(document.document_group_id),
            "version": document.version,
        },
    )
    return DocumentDownload(
        stream=io.BytesIO(content),
        filename=document.original_filename,
        content_type=document.detected_content_type,
        size_bytes=document.size_bytes,
    )


def _document_for_job(job):
    try:
        document = Document.objects.select_related(
            "organization",
            "created_by",
        ).get(scan_job=job)
    except Document.DoesNotExist as exc:
        raise NonRetryableJobError(
            "document_not_found",
            "The document scan request could not be found.",
        ) from exc
    if (
        job.organization_id != document.organization_id
        or job.job_type != Job.Type.MALWARE_SCANNING
        or job.related_resource_type != "document"
        or job.related_resource_id != str(document.pk)
    ):
        raise NonRetryableJobError(
            "invalid_document_scan_job",
            "The document scan job is invalid.",
        )
    return document


def _transition_document_scanning(job):
    with transaction.atomic():
        locked_job = Job.objects.select_for_update().get(pk=job.pk)
        document = Document.objects.select_for_update().get(scan_job=locked_job)
        if locked_job.status == Job.Status.CANCELLED:
            return document
        if document.scan_status in {
            Document.ScanStatus.CLEAN,
            Document.ScanStatus.INFECTED,
            Document.ScanStatus.FAILED,
        }:
            return document
        if document.scan_status != Document.ScanStatus.PENDING:
            raise NonRetryableJobError(
                "invalid_document_scan_state",
                "The document scan is not in a valid state.",
            )
        document.scan_status = Document.ScanStatus.SCANNING
        document.scan_started_at = (
            document.scan_started_at or timezone.now()
        )
        document.safe_error_code = ""
        document.safe_error_message = ""
        document.save(
            update_fields=[
                "scan_status",
                "scan_started_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=document.organization,
            actor=None,
            event_type="document.scan_started",
            target=document,
            description="Private document malware scan started.",
            metadata={
                "attempt": locked_job.attempts,
                "version": document.version,
            },
        )
        return document


def _scanner_failure(error):
    if isinstance(error, RetryableMalwareScannerError):
        return RetryableJobError(error.code, error.safe_message)
    if isinstance(error, NonRetryableMalwareScannerError):
        return NonRetryableJobError(error.code, error.safe_message)
    if isinstance(error, MalwareScannerError):
        return NonRetryableJobError(error.code, error.safe_message)
    if isinstance(error, ImproperlyConfigured):
        return NonRetryableJobError(
            "scanner_configuration_error",
            "The malware scanner is not configured.",
        )
    return RetryableJobError(
        "scanner_unavailable",
        "The malware scanner is temporarily unavailable.",
    )


def execute_document_scan_job(job):
    document = _document_for_job(job)
    document = _transition_document_scanning(job)
    if document.scan_status != Document.ScanStatus.SCANNING:
        return document
    update_job_progress(job.pk, 20)

    try:
        content = _read_and_verify_stored_document(document)
    except DocumentConflict as error:
        raise NonRetryableJobError(error.code, error.message) from None
    update_job_progress(job.pk, 45)

    try:
        result = get_malware_scanner().scan(content)
        if (
            not isinstance(result, MalwareScanResult)
            or not isinstance(result.infected, bool)
            or not str(result.provider).strip()
            or not str(result.version).strip()
            or len(str(result.provider)) > 100
            or len(str(result.version)) > 100
        ):
            raise NonRetryableMalwareScannerError(
                "invalid_scanner_result",
                "The malware scanner returned an invalid result.",
            )
    except Exception as error:
        raise _scanner_failure(error) from None
    update_job_progress(job.pk, 80)

    with transaction.atomic():
        locked_job = Job.objects.select_for_update().get(pk=job.pk)
        document = Document.objects.select_for_update().get(
            pk=document.pk
        )
        if locked_job.status == Job.Status.CANCELLED:
            return document
        if locked_job.status != Job.Status.RUNNING:
            raise NonRetryableJobError(
                "invalid_document_scan_job_state",
                "The document scan job is not in a valid state.",
            )
        if document.scan_status != Document.ScanStatus.SCANNING:
            return document
        now = timezone.now()
        document.scanner_provider = str(result.provider).strip()
        document.scanner_version = str(result.version).strip()
        document.scan_completed_at = now
        if result.infected:
            document.scan_status = Document.ScanStatus.INFECTED
            document.safe_error_code = "malware_detected"
            document.safe_error_message = (
                "The uploaded document did not pass malware scanning."
            )
            event_type = "document.scan_infected"
            description = "Private document malware scan detected a threat."
        else:
            document.scan_status = Document.ScanStatus.CLEAN
            document.released_at = now
            document.safe_error_code = ""
            document.safe_error_message = ""
            event_type = "document.scan_clean"
            description = "Private document passed malware scanning."
        document.save(
            update_fields=[
                "scan_status",
                "scanner_provider",
                "scanner_version",
                "scan_completed_at",
                "released_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=document.organization,
            actor=None,
            event_type=event_type,
            target=document,
            description=description,
            metadata={
                "scanner_provider": document.scanner_provider,
                "scanner_version": document.scanner_version,
                "version": document.version,
            },
        )
        from .collaboration_services import schedule_document_scan_notification

        schedule_document_scan_notification(document)
        return document


def fail_document_scan_for_job(
    *,
    job,
    code,
    message,
    actor=None,
    event_type="document.scan_failed",
    description="Private document malware scan failed safely.",
):
    with transaction.atomic():
        try:
            document = Document.objects.select_for_update().get(scan_job=job)
        except Document.DoesNotExist:
            return None
        if document.scan_status in {
            Document.ScanStatus.CLEAN,
            Document.ScanStatus.INFECTED,
            Document.ScanStatus.FAILED,
        }:
            return document
        document.scan_status = Document.ScanStatus.FAILED
        document.failed_at = timezone.now()
        document.safe_error_code = normalize_error_code(code)
        document.safe_error_message = normalize_error_message(message)
        document.save(
            update_fields=[
                "scan_status",
                "failed_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=document.organization,
            actor=actor,
            event_type=event_type,
            target=document,
            description=description,
            metadata={
                "error_code": document.safe_error_code,
                "version": document.version,
            },
        )
        from .collaboration_services import schedule_document_scan_notification

        schedule_document_scan_notification(document)
        return document


def sync_document_scan_retry(*, job, code, message):
    with transaction.atomic():
        try:
            document = Document.objects.select_for_update().get(scan_job=job)
        except Document.DoesNotExist:
            return None
        if document.scan_status != Document.ScanStatus.SCANNING:
            return document
        document.scan_status = Document.ScanStatus.PENDING
        document.safe_error_code = normalize_error_code(code)
        document.safe_error_message = normalize_error_message(message)
        document.save(
            update_fields=[
                "scan_status",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=document.organization,
            actor=None,
            event_type="document.scan_retry",
            target=document,
            description="Private document malware scan queued for retry.",
            metadata={
                "attempt": job.attempts,
                "error_code": document.safe_error_code,
                "version": document.version,
            },
        )
        return document


def cancel_document_scan_for_job(*, job, actor):
    return fail_document_scan_for_job(
        job=job,
        code="scan_cancelled",
        message="The document malware scan was cancelled.",
        actor=actor,
        event_type="document.scan_cancelled",
        description="Private document malware scan was cancelled.",
    )
