import io
import os
import tempfile
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from core.document_services import (
    DocumentConflict,
    archive_document,
    create_document,
    open_clean_document,
    replace_document,
)
from core.documents.scanners import (
    MalwareScanResult,
    MalwareScanner,
    RetryableMalwareScannerError,
)
from core.documents.storage import (
    DocumentStorageError,
    LocalPrivateStorageAdapter,
)
from core.documents.validation import (
    DocumentUploadValidationError,
    validate_document_upload,
)
from core.job_services import _publish_job, cancel_job
from core.models import AuditEvent, Document, Job, Membership, Opportunity
from core.tasks import cleanup_expired_jobs, execute_job

from .helpers import verified_user, workspace_for


PDF_CONTENT = b"%PDF-1.7\nBuildSight document fixture\n%%EOF"


def pdf_upload(name="feasibility.pdf", content=PDF_CONTENT):
    return SimpleUploadedFile(
        name,
        content,
        content_type="application/pdf",
    )


def office_upload(extension):
    stream = io.BytesIO()
    if extension == "docx":
        member = "word/document.xml"
        content_type = (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document.main+xml"
        )
        reported_type = (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        )
    else:
        member = "xl/workbook.xml"
        content_type = (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet.main+xml"
        )
        reported_type = (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            (
                '<Types xmlns="http://schemas.openxmlformats.org/'
                'package/2006/content-types">'
                f'<Override PartName="/{member}" '
                f'ContentType="{content_type}"/>'
                "</Types>"
            ),
        )
        archive.writestr(member, "<document/>")
    return SimpleUploadedFile(
        f"project.{extension}",
        stream.getvalue(),
        content_type=reported_type,
    )


class ReportedUpload:
    def __init__(self, *, name, content, content_type, size):
        self.name = name
        self.content_type = content_type
        self.size = size
        self._content = content

    def chunks(self):
        yield self._content


class RetryOnceScanner(MalwareScanner):
    def __init__(self):
        self.calls = 0

    def scan(self, content):
        self.calls += 1
        if self.calls == 1:
            raise RetryableMalwareScannerError(
                "scanner_busy",
                "The malware scanner is temporarily busy.",
            )
        return MalwareScanResult(
            infected=False,
            provider="test_retry_scanner",
            version="1",
        )


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=False,
    CELERY_TASK_STORE_EAGER_RESULT=True,
    CELERY_BROKER_URL="memory://",
    CELERY_RESULT_BACKEND="cache+memory://",
    BACKGROUND_JOB_MAX_ATTEMPTS=3,
    BACKGROUND_JOB_RETRY_BACKOFF_SECONDS=1,
    BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS=2,
)
class DocumentCoreTests(TestCase):
    def setUp(self):
        self.storage_directory = tempfile.TemporaryDirectory()
        self.storage_settings = override_settings(
            DOCUMENT_LOCAL_STORAGE_ROOT=self.storage_directory.name,
        )
        self.storage_settings.enable()
        self.addCleanup(self.storage_settings.disable)
        self.addCleanup(self.storage_directory.cleanup)

        self.owner = verified_user("document-core-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Document Core Workspace",
        )
        self.team_member = verified_user(
            "document-core-team@example.com"
        )
        Membership.objects.create(
            organization=self.organization,
            user=self.team_member,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("document-core-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.opportunity = Opportunity.objects.create(
            organization=self.organization,
            name="Document Opportunity",
            created_by=self.owner,
        )

        self.other_owner = verified_user(
            "document-core-other-owner@example.com"
        )
        self.other_organization = workspace_for(
            self.other_owner,
            "Other Document Workspace",
        )

    def create(self, uploaded_file=None, *, actor=None):
        return create_document(
            organization=self.organization,
            actor=actor or self.owner,
            opportunity=self.opportunity,
            stage_record=self.opportunity.stages.get(sequence=2),
            uploaded_file=uploaded_file or pdf_upload(),
            enqueue=False,
        )

    @staticmethod
    def run_job(document):
        return execute_job.apply(
            args=[str(document.scan_job_id)],
            throw=False,
        )

    def test_all_allowed_formats_are_validated_by_content(self):
        uploads = [
            pdf_upload(),
            office_upload("docx"),
            office_upload("xlsx"),
            SimpleUploadedFile(
                "project.csv",
                b"parcel,value\nA-1,100\n",
                content_type="text/csv",
            ),
            SimpleUploadedFile(
                "site.jpg",
                b"\xff\xd8\xffimage-content\xff\xd9",
                content_type="image/jpeg",
            ),
            SimpleUploadedFile(
                "site.jpeg",
                b"\xff\xd8\xffimage-content\xff\xd9",
                content_type="image/jpeg",
            ),
            SimpleUploadedFile(
                "site.png",
                b"\x89PNG\r\n\x1a\nimage-contentIEND\xaeB`\x82",
                content_type="image/png",
            ),
        ]
        validated = [
            validate_document_upload(upload) for upload in uploads
        ]
        self.assertEqual(
            [result.extension for result in validated],
            [".pdf", ".docx", ".xlsx", ".csv", ".jpg", ".jpeg", ".png"],
        )
        self.assertTrue(all(result.sha256 for result in validated))

    def test_validation_checks_extension_mime_signature_actual_size_and_csv_text(self):
        cases = [
            (
                SimpleUploadedFile(
                    "payload.exe",
                    b"payload",
                    content_type="application/octet-stream",
                ),
                "unsupported_extension",
            ),
            (
                SimpleUploadedFile(
                    "wrong.pdf",
                    PDF_CONTENT,
                    content_type="text/plain",
                ),
                "unsupported_content_type",
            ),
            (
                SimpleUploadedFile(
                    "wrong.pdf",
                    b"not a pdf",
                    content_type="application/pdf",
                ),
                "file_signature_mismatch",
            ),
            (
                SimpleUploadedFile(
                    "binary.csv",
                    b"header\x00value",
                    content_type="text/csv",
                ),
                "file_signature_mismatch",
            ),
            (
                ReportedUpload(
                    name="size.pdf",
                    content=PDF_CONTENT,
                    content_type="application/pdf",
                    size=len(PDF_CONTENT) - 1,
                ),
                "file_size_mismatch",
            ),
        ]
        for uploaded_file, code in cases:
            with self.subTest(code=code):
                with self.assertRaises(
                    DocumentUploadValidationError
                ) as raised:
                    validate_document_upload(uploaded_file)
                self.assertEqual(raised.exception.code, code)

        with override_settings(DOCUMENT_MAX_UPLOAD_BYTES=16):
            with self.assertRaises(
                DocumentUploadValidationError
            ) as raised:
                validate_document_upload(
                    ReportedUpload(
                        name="large.pdf",
                        content=PDF_CONTENT,
                        content_type="application/pdf",
                        size=1,
                    )
                )
        self.assertEqual(raised.exception.code, "file_too_large")

    def test_filename_is_basename_sanitized_and_storage_is_random_private(self):
        document = self.create(
            pdf_upload("../../unsafe\r\nname.pdf")
        )
        self.assertEqual(document.original_filename, "unsafe__name.pdf")
        self.assertTrue(
            document.storage_key.startswith(
                f"organizations/{self.organization.pk}/quarantine/"
            )
        )
        self.assertNotIn(document.original_filename, document.storage_key)
        self.assertNotIn(str(document.storage_key), str(
            list(
                AuditEvent.objects.filter(
                    object_id=str(document.pk)
                ).values_list("metadata", flat=True)
            )
        ))
        stored = (
            Path(self.storage_directory.name)
            .joinpath(*document.storage_key.split("/"))
        )
        self.assertTrue(stored.exists())
        if os.name != "nt":
            self.assertEqual(stored.stat().st_mode & 0o777, 0o600)

    def test_quarantine_persists_and_only_clean_documents_download(self):
        document = self.create()
        document.refresh_from_db()
        self.assertEqual(document.scan_status, Document.ScanStatus.PENDING)
        self.assertTrue(document.is_quarantined)
        with self.assertRaises(DocumentConflict) as blocked:
            open_clean_document(document=document, actor=self.viewer)
        self.assertEqual(blocked.exception.code, "document_not_clean")

        result = self.run_job(document)
        self.assertTrue(result.successful(), result.result)
        document.refresh_from_db()
        document.scan_job.refresh_from_db()
        self.assertEqual(document.scan_status, Document.ScanStatus.CLEAN)
        self.assertFalse(document.is_quarantined)
        self.assertEqual(document.scan_job.status, Job.Status.COMPLETED)
        self.assertEqual(document.scanner_provider, "deterministic_fake")
        self.assertEqual(document.scanner_version, "1")
        download = open_clean_document(
            document=document,
            actor=self.viewer,
        )
        self.assertEqual(download.filename, document.original_filename)
        self.assertEqual(download.content_type, "application/pdf")
        self.assertEqual(download.size_bytes, len(PDF_CONTENT))
        self.assertEqual(download.stream.read(), PDF_CONTENT)

    def test_fake_scanner_infected_result_never_becomes_downloadable(self):
        document = self.create(
            pdf_upload(
                "infected.pdf",
                (
                    b"%PDF-1.7\nBUILDSIGHT_TEST_MALWARE\n"
                    b"%%EOF"
                ),
            )
        )
        result = self.run_job(document)
        self.assertTrue(result.successful(), result.result)
        document.refresh_from_db()
        self.assertEqual(
            document.scan_status,
            Document.ScanStatus.INFECTED,
        )
        self.assertEqual(document.safe_error_code, "malware_detected")
        with self.assertRaises(DocumentConflict):
            open_clean_document(document=document, actor=self.owner)

    def test_stored_checksum_mismatch_fails_safely(self):
        document = self.create()
        stored = (
            Path(self.storage_directory.name)
            .joinpath(*document.storage_key.split("/"))
        )
        stored.write_bytes(b"%PDF-1.7\nchanged\n%%EOF")
        result = self.run_job(document)
        self.assertTrue(result.failed())
        document.refresh_from_db()
        document.scan_job.refresh_from_db()
        self.assertEqual(document.scan_status, Document.ScanStatus.FAILED)
        self.assertEqual(
            document.safe_error_code,
            "document_integrity_failed",
        )
        self.assertEqual(document.scan_job.status, Job.Status.FAILED)
        self.assertNotIn(
            str(self.storage_directory.name),
            document.safe_error_message,
        )

    def test_retry_is_bounded_audited_and_returns_document_to_pending(self):
        document = self.create()
        scanner = RetryOnceScanner()
        with patch(
            "core.document_services.get_malware_scanner",
            return_value=scanner,
        ):
            result = self.run_job(document)
        self.assertTrue(result.successful(), result.result)
        document.refresh_from_db()
        document.scan_job.refresh_from_db()
        self.assertEqual(scanner.calls, 2)
        self.assertEqual(document.scan_status, Document.ScanStatus.CLEAN)
        self.assertEqual(document.scan_job.attempts, 2)
        events = list(
            AuditEvent.objects.filter(
                object_id=str(document.pk)
            ).values_list("event_type", flat=True)
        )
        self.assertIn("document.scan_retry", events)
        self.assertIn("document.scan_clean", events)

    def test_cancel_and_publish_failure_fail_closed(self):
        cancelled = self.create(pdf_upload("cancelled.pdf"))
        cancel_job(job=cancelled.scan_job, actor=self.owner)
        cancelled.refresh_from_db()
        self.assertEqual(cancelled.scan_status, Document.ScanStatus.FAILED)
        self.assertEqual(cancelled.safe_error_code, "scan_cancelled")

        failed_publish = self.create(pdf_upload("publish-failed.pdf"))
        with patch(
            "core.tasks.execute_job.apply_async",
            side_effect=OSError("private broker location"),
        ):
            _publish_job(
                str(failed_publish.scan_job_id),
                str(failed_publish.scan_job.task_id),
            )
        failed_publish.refresh_from_db()
        self.assertEqual(
            failed_publish.scan_status,
            Document.ScanStatus.FAILED,
        )
        self.assertEqual(
            failed_publish.safe_error_code,
            "queue_publish_failed",
        )
        self.assertNotIn(
            "private broker",
            failed_publish.safe_error_message,
        )

    def test_expired_job_cleanup_preserves_clean_document_and_download(self):
        document = self.create(pdf_upload("retained.pdf"))
        result = self.run_job(document)
        self.assertTrue(result.successful(), result.result)
        document.refresh_from_db()
        job_id = document.scan_job_id
        Job.objects.filter(pk=job_id).update(
            expires_at=timezone.now() - timedelta(days=1)
        )

        with patch("core.tasks.current_app.backend.cleanup"):
            cleanup = cleanup_expired_jobs.apply(throw=False)
        self.assertTrue(cleanup.successful(), cleanup.result)
        self.assertFalse(Job.objects.filter(pk=job_id).exists())
        document.refresh_from_db()
        self.assertIsNone(document.scan_job_id)
        self.assertEqual(document.scan_status, Document.ScanStatus.CLEAN)
        download = open_clean_document(
            document=document,
            actor=self.viewer,
        )
        self.assertEqual(download.stream.read(), PDF_CONTENT)

    def test_roles_and_workspace_isolation_are_enforced_by_services(self):
        with self.assertRaises(PermissionDenied):
            self.create(actor=self.viewer)
        team_document = self.create(
            pdf_upload("team.pdf"),
            actor=self.team_member,
        )
        self.run_job(team_document)
        team_document.refresh_from_db()
        with self.assertRaises(PermissionDenied):
            open_clean_document(
                document=team_document,
                actor=self.other_owner,
            )

    def test_replacement_is_immutable_and_archive_covers_entire_lineage(self):
        first = self.create()
        self.run_job(first)
        first.refresh_from_db()
        second = replace_document(
            document=first,
            actor=self.team_member,
            uploaded_file=pdf_upload("revision.pdf"),
            enqueue=False,
        )
        first.refresh_from_db()
        self.assertFalse(first.is_current)
        self.assertTrue(second.is_current)
        self.assertEqual(second.version, 2)
        self.assertEqual(second.replaces_id, first.pk)
        self.assertEqual(second.document_group_id, first.document_group_id)
        self.assertNotEqual(second.storage_key, first.storage_key)

        first.original_filename = "changed.pdf"
        with self.assertRaises(ValidationError):
            first.save()
        first.refresh_from_db()
        first.scanner_version = "tampered"
        with self.assertRaises(ValidationError):
            first.save()
        first.refresh_from_db()
        with self.assertRaises(ValidationError):
            first.delete()
        with self.assertRaises(ValidationError):
            Document.objects.filter(pk=first.pk).delete()

        archived = archive_document(document=second, actor=self.owner)
        self.assertEqual(archived.pk, second.pk)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertTrue(first.is_archived)
        self.assertTrue(second.is_archived)
        download = open_clean_document(document=first, actor=self.viewer)
        self.assertEqual(download.stream.read(), PDF_CONTENT)
        with self.assertRaises(DocumentConflict) as blocked:
            replace_document(
                document=second,
                actor=self.owner,
                uploaded_file=pdf_upload("blocked.pdf"),
                enqueue=False,
            )
        self.assertEqual(blocked.exception.code, "document_archived")
        self.assertEqual(Document.objects.count(), 2)

    def test_local_storage_normalizes_os_errors_and_rejects_traversal(self):
        adapter = LocalPrivateStorageAdapter(
            root=self.storage_directory.name
        )
        with self.assertRaises(DocumentStorageError):
            adapter.save("../escape.pdf", PDF_CONTENT)
        with patch("pathlib.Path.open", side_effect=PermissionError):
            with self.assertRaises(DocumentStorageError):
                adapter.open(
                    f"organizations/{self.organization.pk}/missing.pdf"
                )
        with patch("core.documents.storage.os.open", side_effect=OSError):
            with self.assertRaises(DocumentStorageError):
                adapter.save(
                    f"organizations/{self.organization.pk}/new.pdf",
                    PDF_CONTENT,
                )
