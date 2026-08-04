import io
import tempfile
import zipfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.models import AuditEvent, Document, Membership, Opportunity

from .helpers import parcel_payload, verified_user, workspace_for


PDF_CONTENT = b"%PDF-1.7\nBuildSight document fixture\n%%EOF"


def pdf_upload(name="feasibility.pdf", content=PDF_CONTENT):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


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


class DocumentApiTests(APITestCase):
    def setUp(self):
        self.storage_directory = tempfile.TemporaryDirectory()
        self.document_settings = override_settings(
            DOCUMENT_LOCAL_STORAGE_ROOT=self.storage_directory.name,
        )
        self.document_settings.enable()

        self.owner_a = verified_user("documents-owner-a@example.com")
        self.organization_a = workspace_for(
            self.owner_a,
            "Document Workspace A",
        )
        self.team_a = verified_user("documents-team-a@example.com")
        Membership.objects.create(
            organization=self.organization_a,
            user=self.team_a,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer_a = verified_user("documents-viewer-a@example.com")
        Membership.objects.create(
            organization=self.organization_a,
            user=self.viewer_a,
            role=Membership.Role.VIEWER,
        )
        self.owner_b = verified_user("documents-owner-b@example.com")
        self.organization_b = workspace_for(
            self.owner_b,
            "Document Workspace B",
        )

        self.client.force_authenticate(self.owner_a)
        self.opportunity_a = self.create_opportunity(
            self.owner_a,
            "Opportunity A",
            "100 Document Avenue",
        )
        self.other_opportunity_a = self.create_opportunity(
            self.owner_a,
            "Opportunity A2",
            "200 Document Avenue",
        )
        self.opportunity_b = self.create_opportunity(
            self.owner_b,
            "Opportunity B",
            "300 Document Avenue",
        )
        self.client.force_authenticate(self.owner_a)

    def tearDown(self):
        self.document_settings.disable()
        self.storage_directory.cleanup()
        super().tearDown()

    def create_opportunity(self, actor, name, address):
        self.client.force_authenticate(actor)
        created = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(name=name, address=address),
            format="json",
        )
        self.assertEqual(
            created.status_code,
            status.HTTP_201_CREATED,
            created.data,
        )
        return Opportunity.objects.get(pk=created.data["id"])

    def upload(
        self,
        *,
        opportunity=None,
        stage_record=None,
        uploaded_file=None,
        expected_status=status.HTTP_201_CREATED,
    ):
        payload = {
            "opportunity": str((opportunity or self.opportunity_a).pk),
            "file": uploaded_file or pdf_upload(),
        }
        if stage_record is not None:
            payload["stage_record"] = str(stage_record.pk)
        response = self.client.post(
            reverse("document-list"),
            payload,
            format="multipart",
        )
        self.assertEqual(response.status_code, expected_status, response.data)
        return response

    @staticmethod
    def response_keys(value):
        keys = set()
        if isinstance(value, dict):
            for key, nested in value.items():
                keys.add(str(key).lower())
                keys.update(DocumentApiTests.response_keys(nested))
        elif isinstance(value, (list, tuple)):
            for nested in value:
                keys.update(DocumentApiTests.response_keys(nested))
        return keys

    @staticmethod
    def transition_scan(document, scan_status):
        document.scan_status = Document.ScanStatus.SCANNING
        document.scan_started_at = timezone.now()
        document.save(
            update_fields=[
                "scan_status",
                "scan_started_at",
                "updated_at",
            ]
        )
        now = timezone.now()
        document.scan_status = scan_status
        document.scanner_provider = "test_scanner"
        document.scanner_version = "1"
        document.scan_completed_at = now
        if scan_status == Document.ScanStatus.CLEAN:
            document.released_at = now
        elif scan_status == Document.ScanStatus.INFECTED:
            document.safe_error_code = "malware_detected"
            document.safe_error_message = "The document did not pass scanning."
        elif scan_status == Document.ScanStatus.FAILED:
            document.failed_at = now
            document.safe_error_code = "scan_failed"
            document.safe_error_message = "The document scan failed safely."
        document.save()
        document.refresh_from_db()
        return document

    def assert_no_private_locator(self, payload):
        keys = self.response_keys(payload)
        self.assertNotIn("storage_key", keys)
        self.assertNotIn("storage_path", keys)
        self.assertNotIn("local_path", keys)
        self.assertNotIn("download_token", keys)
        self.assertNotIn("download_url", keys)

    def test_upload_and_replace_are_blocked_when_uploads_disabled(self):
        stage = self.opportunity_a.stages.get(sequence=2)
        created = self.upload(stage_record=stage)
        document_id = created.data["id"]

        with override_settings(DOCUMENT_UPLOADS_ENABLED=False):
            self.upload(
                stage_record=stage,
                expected_status=status.HTTP_403_FORBIDDEN,
            )
            blocked_replace = self.client.post(
                reverse("document-replace", args=[document_id]),
                {"file": pdf_upload(name="replacement.pdf")},
                format="multipart",
            )
        self.assertEqual(
            blocked_replace.status_code,
            status.HTTP_403_FORBIDDEN,
            blocked_replace.data,
        )

    def test_upload_list_detail_and_refresh_persist_without_private_locators(self):
        stage = self.opportunity_a.stages.get(sequence=2)
        created = self.upload(stage_record=stage)
        self.assertEqual(
            str(created.data["opportunity"]),
            str(self.opportunity_a.pk),
        )
        self.assertEqual(str(created.data["stage_record"]), str(stage.pk))
        self.assertEqual(created.data["version"], 1)
        self.assertTrue(created.data["is_current"])
        self.assertEqual(created.data["scan_status"], Document.ScanStatus.PENDING)
        self.assertEqual(created.data["allowed_actions"], ["replace", "archive"])
        self.assertIsInstance(created.data["scan_job"], dict)
        self.assert_no_private_locator(created.data)

        document = Document.objects.get(pk=created.data["id"])
        self.assertEqual(document.organization, self.organization_a)
        self.assertEqual(document.created_by, self.owner_a)
        self.assertTrue(document.storage_key)
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.uploaded",
                object_id=str(document.pk),
            ).exists()
        )

        refreshed_browser = APIClient()
        refreshed_browser.force_authenticate(self.owner_a)
        detail = refreshed_browser.get(
            reverse("document-detail", args=[document.pk])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK, detail.data)
        self.assertEqual(detail.data["id"], str(document.pk))
        self.assert_no_private_locator(detail.data)

        listing = refreshed_browser.get(
            reverse("document-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "stage_record": str(stage.pk),
                "scan_status": Document.ScanStatus.PENDING,
                "archived": "false",
            },
        )
        self.assertEqual(listing.status_code, status.HTTP_200_OK, listing.data)
        self.assertEqual([item["id"] for item in listing.data], [str(document.pk)])

    def test_owner_team_and_viewer_roles_and_each_download_is_reauthorized(self):
        self.client.force_authenticate(self.team_a)
        created = self.upload(uploaded_file=pdf_upload("team.pdf"))
        document = Document.objects.get(pk=created.data["id"])

        self.client.force_authenticate(self.viewer_a)
        listing = self.client.get(reverse("document-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data[0]["allowed_actions"], [])

        denied_upload = self.client.post(
            reverse("document-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "file": pdf_upload("viewer.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(
            denied_upload.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        denied_replace = self.client.post(
            reverse("document-replace", args=[document.pk]),
            {"file": pdf_upload("viewer-replacement.pdf")},
            format="multipart",
        )
        self.assertEqual(
            denied_replace.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        denied_archive = self.client.post(
            reverse("document-archive", args=[document.pk]),
            {},
            format="json",
        )
        self.assertEqual(
            denied_archive.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        quarantined = self.client.get(
            reverse("document-download", args=[document.pk])
        )
        self.assertEqual(
            quarantined.status_code,
            status.HTTP_409_CONFLICT,
        )

        self.transition_scan(document, Document.ScanStatus.CLEAN)
        first_download = self.client.get(
            reverse("document-download", args=[document.pk])
        )
        self.assertEqual(
            first_download.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            b"".join(first_download.streaming_content),
            PDF_CONTENT,
        )
        self.assertEqual(
            first_download["Cache-Control"],
            "private, no-store",
        )
        self.assertEqual(
            first_download["X-Content-Type-Options"],
            "nosniff",
        )
        second_download = self.client.get(
            reverse("document-download", args=[document.pk])
        )
        self.assertEqual(second_download.status_code, status.HTTP_200_OK)
        b"".join(second_download.streaming_content)

        self.client.force_authenticate(self.owner_b)
        switched_workspace = self.client.get(
            reverse("document-download", args=[document.pk])
        )
        self.assertEqual(
            switched_workspace.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.downloaded",
                object_id=str(document.pk),
            ).count(),
            2,
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_b,
                event_type="document.access_blocked",
                object_id=str(document.pk),
            ).exists()
        )
        self.assertGreaterEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.access_blocked",
            ).count(),
            4,
        )

    def test_cross_workspace_ids_are_generic_404_and_audited_to_requester(self):
        self.client.force_authenticate(self.owner_b)
        foreign_created = self.upload(
            opportunity=self.opportunity_b,
            uploaded_file=pdf_upload("workspace-b.pdf"),
        )
        foreign_document = Document.objects.get(pk=foreign_created.data["id"])

        self.client.force_authenticate(self.owner_a)
        attempts = [
            self.client.get(
                reverse("document-detail", args=[foreign_document.pk])
            ),
            self.client.get(
                reverse("document-download", args=[foreign_document.pk])
            ),
            self.client.post(
                reverse("document-replace", args=[foreign_document.pk]),
                {"file": pdf_upload("foreign-replacement.pdf")},
                format="multipart",
            ),
            self.client.post(
                reverse("document-archive", args=[foreign_document.pk]),
                {},
                format="json",
            ),
        ]
        for response in attempts:
            self.assertEqual(
                response.status_code,
                status.HTTP_404_NOT_FOUND,
                response.data,
            )
            self.assertEqual(response.data["detail"], "Document not found.")

        foreign_opportunity = self.client.post(
            reverse("document-list"),
            {
                "opportunity": str(self.opportunity_b.pk),
                "file": pdf_upload("foreign-opportunity.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(
            foreign_opportunity.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        foreign_stage = self.client.post(
            reverse("document-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "stage_record": str(
                    self.opportunity_b.stages.get(sequence=1).pk
                ),
                "file": pdf_upload("foreign-stage.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(
            foreign_stage.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertFalse(
            Document.objects.filter(
                organization=self.organization_a,
            ).exists()
        )
        self.assertGreaterEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.access_blocked",
            ).count(),
            6,
        )
        self.assertFalse(
            AuditEvent.objects.filter(
                organization=self.organization_b,
                event_type="document.access_blocked",
            ).exists()
        )

    def test_stage_must_belong_to_opportunity(self):
        unrelated_stage = self.other_opportunity_a.stages.get(sequence=3)
        response = self.client.post(
            reverse("document-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "stage_record": str(unrelated_stage.pk),
                "file": pdf_upload("wrong-stage.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(Document.objects.exists())
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.access_blocked",
            ).exists()
        )

    def test_rejected_uploads_return_safe_codes_and_audit_no_unsafe_details(self):
        cases = [
            (
                SimpleUploadedFile(
                    "payload.exe",
                    b"executable",
                    content_type="application/octet-stream",
                ),
                "unsupported_extension",
                status.HTTP_400_BAD_REQUEST,
            ),
            (
                SimpleUploadedFile(
                    "wrong-mime.pdf",
                    PDF_CONTENT,
                    content_type="text/plain",
                ),
                "unsupported_content_type",
                status.HTTP_400_BAD_REQUEST,
            ),
            (
                SimpleUploadedFile(
                    "bad-signature.pdf",
                    b"not a PDF",
                    content_type="application/pdf",
                ),
                "file_signature_mismatch",
                status.HTTP_400_BAD_REQUEST,
            ),
        ]
        for uploaded_file, expected_code, expected_status in cases:
            response = self.upload(
                uploaded_file=uploaded_file,
                expected_status=expected_status,
            )
            self.assertEqual(response.data["code"], expected_code)
            self.assertNotIn("storage", str(response.data).lower())

        with override_settings(DOCUMENT_MAX_UPLOAD_BYTES=16):
            oversized = self.upload(
                uploaded_file=pdf_upload(
                    "too-large.pdf",
                    PDF_CONTENT + (b"x" * 32),
                ),
                expected_status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        self.assertEqual(oversized.data["code"], "file_too_large")
        self.assertFalse(Document.objects.exists())

        rejected = AuditEvent.objects.filter(
            organization=self.organization_a,
            event_type="document.upload_rejected",
        )
        self.assertEqual(rejected.count(), 4)
        for event in rejected:
            self.assertNotIn("\r", event.metadata["filename"])
            self.assertNotIn("\n", event.metadata["filename"])
            self.assertNotIn("storage", str(event.metadata).lower())
            self.assertNotIn("path", str(event.metadata).lower())

    def test_every_paid_beta_format_passes_api_validation(self):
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
                "site.png",
                (
                    b"\x89PNG\r\n\x1a\n"
                    b"image-content"
                    b"IEND\xaeB`\x82"
                ),
                content_type="image/png",
            ),
        ]
        for uploaded_file in uploads:
            response = self.upload(uploaded_file=uploaded_file)
            self.assert_no_private_locator(response.data)
        self.assertEqual(
            Document.objects.filter(
                organization=self.organization_a,
            ).count(),
            6,
        )

    def test_download_fails_closed_for_pending_infected_and_failed_documents(self):
        pending = Document.objects.get(pk=self.upload().data["id"])
        infected = Document.objects.get(
            pk=self.upload(
                uploaded_file=pdf_upload("infected.pdf")
            ).data["id"]
        )
        failed = Document.objects.get(
            pk=self.upload(
                uploaded_file=pdf_upload("failed.pdf")
            ).data["id"]
        )
        self.transition_scan(infected, Document.ScanStatus.INFECTED)
        self.transition_scan(failed, Document.ScanStatus.FAILED)

        for document in [pending, infected, failed]:
            response = self.client.get(
                reverse("document-download", args=[document.pk])
            )
            self.assertEqual(
                response.status_code,
                status.HTTP_409_CONFLICT,
                response.data,
            )
            self.assertIn("code", response.data)
            self.assertEqual(response.data["code"], "document_not_clean")
            self.assertNotIn("storage", str(response.data).lower())
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.access_blocked",
            ).count(),
            3,
        )

    def test_replace_versions_and_archive_preserve_downloadable_lineage(self):
        first = Document.objects.get(pk=self.upload().data["id"])
        self.transition_scan(first, Document.ScanStatus.CLEAN)
        replaced = self.client.post(
            reverse("document-replace", args=[first.pk]),
            {"file": pdf_upload("feasibility-revised.pdf")},
            format="multipart",
        )
        self.assertEqual(
            replaced.status_code,
            status.HTTP_201_CREATED,
            replaced.data,
        )
        second = Document.objects.get(pk=replaced.data["id"])
        first.refresh_from_db()
        self.assertEqual(second.document_group_id, first.document_group_id)
        self.assertEqual(second.version, 2)
        self.assertEqual(second.replaces_id, first.id)
        self.assertTrue(second.is_current)
        self.assertFalse(first.is_current)
        self.assert_no_private_locator(replaced.data)
        historical = self.client.get(
            reverse("document-detail", args=[first.pk])
        )
        self.assertEqual(historical.status_code, status.HTTP_200_OK)
        self.assertEqual(historical.data["allowed_actions"], ["download"])
        self.transition_scan(second, Document.ScanStatus.CLEAN)

        archived = self.client.post(
            reverse("document-archive", args=[second.pk]),
            {},
            format="json",
        )
        self.assertEqual(archived.status_code, status.HTTP_200_OK, archived.data)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertIsNotNone(first.archived_at)
        self.assertIsNotNone(second.archived_at)
        self.assertEqual(archived.data["allowed_actions"], ["download"])

        history = self.client.get(
            reverse("document-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "archived": "true",
            },
        )
        self.assertEqual(history.status_code, status.HTTP_200_OK, history.data)
        self.assertEqual(len(history.data), 2)
        self.assertEqual(
            {item["document_group_id"] for item in history.data},
            {str(first.document_group_id)},
        )

        for document in [first, second]:
            download = self.client.get(
                reverse("document-download", args=[document.pk])
            )
            self.assertEqual(download.status_code, status.HTTP_200_OK)
            b"".join(download.streaming_content)

        blocked_replace = self.client.post(
            reverse("document-replace", args=[second.pk]),
            {"file": pdf_upload("after-archive.pdf")},
            format="multipart",
        )
        self.assertEqual(
            blocked_replace.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.replaced",
                object_id=str(first.pk),
            ).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="document.archived",
            ).exists()
        )
