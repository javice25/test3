import tempfile
import uuid
from datetime import timedelta
from pathlib import Path

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.job_services import begin_job_attempt, fail_job
from core.models import (
    AuditEvent,
    ExportRecord,
    Membership,
    Opportunity,
    Parcel,
)
from core.report_services import approve_export, create_export
from core.tasks import execute_job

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
    EXPORT_RETENTION_DAYS=30,
    EXPORT_CLEANUP_BATCH_SIZE=100,
    EXPORT_MAX_CSV_ROWS=10000,
    EXPORT_STORAGE_ADAPTER_CLASS=(
        "core.exports.storage.LocalExportStorageAdapter"
    ),
)
class ReportExportApiTests(APITestCase):
    def setUp(self):
        self.storage_directory = tempfile.TemporaryDirectory()
        self.storage_settings = override_settings(
            EXPORT_LOCAL_STORAGE_ROOT=self.storage_directory.name,
        )
        self.storage_settings.enable()

        self.owner = verified_user("export-api-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Export API Workspace",
        )
        self.team_member = verified_user("export-api-team@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.team_member,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("export-api-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.opportunity = self.make_opportunity(
            self.organization,
            self.owner,
            "API Opportunity",
        )

        self.foreign_owner = verified_user("export-api-foreign@example.com")
        self.foreign_organization = workspace_for(
            self.foreign_owner,
            "Foreign Export Workspace",
        )
        self.foreign_opportunity = self.make_opportunity(
            self.foreign_organization,
            self.foreign_owner,
            "Foreign API Opportunity",
        )
        self.client.force_authenticate(self.owner)

    def tearDown(self):
        self.storage_settings.disable()
        self.storage_directory.cleanup()
        super().tearDown()

    @staticmethod
    def make_opportunity(organization, actor, name):
        opportunity = Opportunity.objects.create(
            organization=organization,
            code=f"API-{uuid.uuid4().hex[:8]}",
            name=name,
            description="Opportunity used for export API tests.",
            current_stage=1,
            created_by=actor,
            owner=actor.membership,
        )
        Parcel.objects.create(
            opportunity=opportunity,
            name=f"{name} Parcel",
            address_line1="100 Report Lane",
            city="Austin",
            state="TX",
            postal_code="78701",
            county="Travis",
            parcel_number=f"APN-{uuid.uuid4().hex[:8]}",
            lot_size_acres="5.0000",
            asking_price="900000.00",
        )
        return opportunity

    def authenticate(self, user):
        self.client.force_authenticate(user)

    def create_csv_service(
        self,
        *,
        actor=None,
        organization=None,
        key=None,
    ):
        export, created = create_export(
            organization=organization or self.organization,
            actor=actor or self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={"state": "TX", "ordering": "name"},
            idempotency_key=key or f"api-export-{uuid.uuid4()}",
            enqueue=False,
        )
        self.assertTrue(created)
        return export

    def complete(self, export):
        result = execute_job.apply(
            args=[str(export.job_id)],
            throw=False,
        )
        self.assertTrue(result.successful(), result.result)
        export.refresh_from_db()
        self.assertEqual(export.status, ExportRecord.Status.COMPLETED)
        return export

    def events(self, export):
        return AuditEvent.objects.filter(
            organization=export.organization,
            object_type="core.exportrecord",
            object_id=str(export.pk),
        )

    def test_owner_and_team_create_and_duplicate_requests_are_idempotent(self):
        payload = {
            "export_type": ExportRecord.Type.OPPORTUNITY_CSV,
            "filters": {
                "state": "tx",
                "county": "Travis",
                "ordering": "name",
            },
            "idempotency_key": "api-idempotent-export",
        }
        response = self.client.post(
            reverse("export-list"),
            payload,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["idempotent_replay"])
        export_id = response.data["id"]
        self.assertNotIn("storage_key", response.data)
        self.assertNotIn("request_snapshot", response.data)
        self.assertEqual(
            response.data["job"]["related_resource_type"],
            "export",
        )

        replay = self.client.post(
            reverse("export-list"),
            payload,
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        self.assertTrue(replay.data["idempotent_replay"])
        self.assertEqual(replay.data["id"], export_id)
        self.assertEqual(
            self.events(ExportRecord.objects.get(pk=export_id)).filter(
                event_type="export.created"
            ).count(),
            1,
        )

        conflict = self.client.post(
            reverse("export-list"),
            {
                **payload,
                "filters": {"state": "CA"},
            },
            format="json",
        )
        self.assertEqual(conflict.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(conflict.data["code"], "idempotency_conflict")

        self.authenticate(self.team_member)
        team_response = self.client.post(
            reverse("export-list"),
            {
                "export_type": ExportRecord.Type.OPPORTUNITY_CSV,
                "filters": {},
                "idempotency_key": "team-created-export",
            },
            format="json",
        )
        self.assertEqual(
            team_response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_viewer_is_read_only_and_sees_only_owner_approved_exports(self):
        export = self.complete(
            self.create_csv_service(actor=self.team_member)
        )
        self.authenticate(self.viewer)
        denied = self.client.post(
            reverse("export-list"),
            {
                "export_type": ExportRecord.Type.OPPORTUNITY_CSV,
                "filters": {},
                "idempotency_key": "viewer-create",
            },
            format="json",
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        hidden_list = self.client.get(reverse("export-list"))
        self.assertEqual(hidden_list.status_code, status.HTTP_200_OK)
        self.assertEqual(hidden_list.data, [])
        hidden_detail = self.client.get(
            reverse("export-detail", args=[export.pk])
        )
        self.assertEqual(hidden_detail.status_code, status.HTTP_404_NOT_FOUND)

        export, created = approve_export(export=export, actor=self.owner)
        self.assertTrue(created)
        visible_list = self.client.get(reverse("export-list"))
        self.assertEqual(visible_list.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in visible_list.data],
            [str(export.pk)],
        )
        visible_detail = self.client.get(
            reverse("export-detail", args=[export.pk])
        )
        self.assertEqual(visible_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(visible_detail.data["allowed_actions"], ["download"])

    def test_viewer_job_api_hides_unapproved_export_jobs_until_approval(self):
        export = self.complete(self.create_csv_service())
        self.authenticate(self.viewer)

        hidden_list = self.client.get(reverse("job-list"))
        self.assertEqual(hidden_list.status_code, status.HTTP_200_OK)
        self.assertNotIn(
            str(export.job_id),
            {item["id"] for item in hidden_list.data},
        )
        hidden_detail = self.client.get(
            reverse("job-detail", args=[export.job_id])
        )
        self.assertEqual(hidden_detail.status_code, status.HTTP_404_NOT_FOUND)

        approve_export(export=export, actor=self.owner)
        visible_list = self.client.get(reverse("job-list"))
        self.assertEqual(visible_list.status_code, status.HTTP_200_OK)
        self.assertIn(
            str(export.job_id),
            {item["id"] for item in visible_list.data},
        )
        visible_detail = self.client.get(
            reverse("job-detail", args=[export.job_id])
        )
        self.assertEqual(visible_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(visible_detail.data["id"], str(export.job_id))

    def test_only_owner_can_approve_for_viewer_access(self):
        export = self.complete(self.create_csv_service())
        self.authenticate(self.team_member)
        denied = self.client.post(
            reverse("export-approve", args=[export.pk]),
            {},
            format="json",
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        export.refresh_from_db()
        self.assertFalse(export.is_approved)

        self.authenticate(self.owner)
        approved = self.client.post(
            reverse("export-approve", args=[export.pk]),
            {},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        self.assertTrue(approved.data["is_approved"])
        self.assertEqual(
            approved.data["approved_by_email"],
            self.owner.email,
        )
        self.assertEqual(
            self.events(export).filter(event_type="export.approved").count(),
            1,
        )
        replay = self.client.post(
            reverse("export-approve", args=[export.pk]),
            {},
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.events(export).filter(event_type="export.approved").count(),
            1,
        )

    def test_private_download_has_safe_headers_and_hides_storage_metadata(self):
        export = self.complete(self.create_csv_service())
        detail = self.client.get(
            reverse("export-detail", args=[export.pk])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertNotIn("storage_key", detail.data)
        self.assertNotIn("sha256", detail.data)
        self.assertNotIn("request_snapshot", detail.data)
        self.assertNotIn(
            self.storage_directory.name,
            str(detail.data),
        )

        response = self.client.get(
            reverse("export-download", args=[export.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        content = b"".join(response.streaming_content)
        self.assertEqual(len(content), export.size_bytes)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response["Pragma"], "no-cache")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(
            self.events(export).filter(
                event_type="export.downloaded"
            ).count(),
            1,
        )

    def test_pending_failed_cancelled_expired_and_tampered_files_are_blocked(self):
        pending = self.create_csv_service(key="pending-download")
        pending_response = self.client.get(
            reverse("export-download", args=[pending.pk])
        )
        self.assertEqual(
            pending_response.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(
            pending_response.data["code"],
            "export_not_downloadable",
        )

        failed = self.create_csv_service(key="failed-download")
        begin_job_attempt(failed.job_id)
        fail_job(
            failed.job_id,
            code="generation_failed",
            message="The export failed safely.",
        )
        failed_response = self.client.get(
            reverse("export-download", args=[failed.pk])
        )
        self.assertEqual(
            failed_response.status_code,
            status.HTTP_409_CONFLICT,
        )

        cancelled = self.create_csv_service(key="cancelled-download")
        cancelled_response = self.client.post(
            reverse("export-cancel", args=[cancelled.pk]),
            {},
            format="json",
        )
        self.assertEqual(
            cancelled_response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            cancelled_response.data["status"],
            ExportRecord.Status.CANCELLED,
        )
        self.assertEqual(
            self.events(cancelled).filter(
                event_type="export.cancelled"
            ).count(),
            1,
        )

        expired = self.complete(
            self.create_csv_service(key="expired-download")
        )
        ExportRecord._base_manager.filter(pk=expired.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        expired_response = self.client.get(
            reverse("export-download", args=[expired.pk])
        )
        self.assertEqual(
            expired_response.status_code,
            status.HTTP_409_CONFLICT,
        )
        expired.refresh_from_db()
        self.assertEqual(expired.status, ExportRecord.Status.EXPIRED)
        self.assertIsNone(expired.storage_key)

        tampered = self.complete(
            self.create_csv_service(key="tampered-download")
        )
        stored_path = Path(self.storage_directory.name).joinpath(
            *tampered.storage_key.split("/")
        )
        stored_path.write_bytes(b"tampered")
        tampered_response = self.client.get(
            reverse("export-download", args=[tampered.pk])
        )
        self.assertEqual(
            tampered_response.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(
            tampered_response.data["code"],
            "export_integrity_failed",
        )
        self.assertNotIn(
            self.storage_directory.name,
            str(tampered_response.data),
        )

    def test_failed_cancelled_and_expired_records_can_retry_without_overwrite(self):
        failed = self.create_csv_service(key="source-failed")
        begin_job_attempt(failed.job_id)
        fail_job(
            failed.job_id,
            code="source_failed",
            message="Safe source failure.",
        )
        self.authenticate(self.team_member)
        retried = self.client.post(
            reverse("export-retry", args=[failed.pk]),
            {"idempotency_key": "failed-retry-api"},
            format="json",
        )
        self.assertEqual(retried.status_code, status.HTTP_201_CREATED)
        self.assertEqual(str(retried.data["retry_of"]), str(failed.pk))
        self.assertEqual(retried.data["status"], ExportRecord.Status.QUEUED)
        failed.refresh_from_db()
        self.assertEqual(failed.status, ExportRecord.Status.FAILED)

        replay = self.client.post(
            reverse("export-retry", args=[failed.pk]),
            {"idempotency_key": "failed-retry-api"},
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        self.assertTrue(replay.data["idempotent_replay"])
        self.assertEqual(replay.data["id"], retried.data["id"])

        cancelled = self.create_csv_service(key="source-cancelled")
        cancelled_response = self.client.post(
            reverse("export-cancel", args=[cancelled.pk]),
            {},
            format="json",
        )
        self.assertEqual(
            cancelled_response.status_code,
            status.HTTP_200_OK,
        )
        cancelled_retry = self.client.post(
            reverse("export-retry", args=[cancelled.pk]),
            {"idempotency_key": "cancelled-retry-api"},
            format="json",
        )
        self.assertEqual(
            cancelled_retry.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            str(cancelled_retry.data["retry_of"]),
            str(cancelled.pk),
        )
        cancelled.refresh_from_db()
        self.assertEqual(
            cancelled.status,
            ExportRecord.Status.CANCELLED,
        )

        expired = self.complete(
            self.create_csv_service(key="source-expired")
        )
        ExportRecord._base_manager.filter(pk=expired.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        expired_download = self.client.get(
            reverse("export-download", args=[expired.pk])
        )
        self.assertEqual(
            expired_download.status_code,
            status.HTTP_409_CONFLICT,
        )
        expired.refresh_from_db()
        self.assertEqual(expired.status, ExportRecord.Status.EXPIRED)
        expired_retry = self.client.post(
            reverse("export-retry", args=[expired.pk]),
            {"idempotency_key": "expired-retry-api"},
            format="json",
        )
        self.assertEqual(
            expired_retry.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            str(expired_retry.data["retry_of"]),
            str(expired.pk),
        )

    def test_complete_workspace_isolation_for_list_detail_and_actions(self):
        foreign_export = self.create_csv_service(
            actor=self.foreign_owner,
            organization=self.foreign_organization,
            key="foreign-export",
        )
        self.assertEqual(self.client.get(reverse("export-list")).data, [])
        action_urls = [
            reverse("export-detail", args=[foreign_export.pk]),
            reverse("export-download", args=[foreign_export.pk]),
        ]
        for url in action_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_404_NOT_FOUND,
                )
                self.assertNotIn(
                    self.foreign_organization.name,
                    str(getattr(response, "data", "")),
                )
        for action in ("cancel", "retry", "approve"):
            body = (
                {"idempotency_key": f"foreign-{action}"}
                if action == "retry"
                else {}
            )
            response = self.client.post(
                reverse(f"export-{action}", args=[foreign_export.pk]),
                body,
                format="json",
            )
            self.assertEqual(
                response.status_code,
                status.HTTP_404_NOT_FOUND,
            )
        self.assertFalse(
            AuditEvent.objects.filter(
                organization=self.foreign_organization,
                event_type="export.access_blocked",
                actor=self.owner,
            ).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization,
                event_type="export.access_blocked",
                actor=self.owner,
            ).exists()
        )

    def test_corrupted_cross_workspace_links_fail_closed_before_serialization(self):
        opportunity_link, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_SUMMARY,
            opportunity_id=self.opportunity.pk,
            idempotency_key="corrupt-opportunity-link",
            enqueue=False,
        )
        job_link = self.create_csv_service(key="corrupt-job-link")
        retry_link = self.create_csv_service(key="corrupt-retry-link")
        requester_link = self.complete(
            self.create_csv_service(key="corrupt-requester-link")
        )
        approve_export(export=requester_link, actor=self.owner)
        job_creator_link = self.complete(
            self.create_csv_service(key="corrupt-job-creator-link")
        )
        approve_export(export=job_creator_link, actor=self.owner)
        foreign_approver_link = self.complete(
            self.create_csv_service(key="corrupt-foreign-approver-link")
        )
        team_approver_link = self.complete(
            self.create_csv_service(key="corrupt-team-approver-link")
        )
        foreign_job_source = self.create_csv_service(
            actor=self.foreign_owner,
            organization=self.foreign_organization,
            key="foreign-job-source",
        )
        foreign_retry_source = self.create_csv_service(
            actor=self.foreign_owner,
            organization=self.foreign_organization,
            key="foreign-retry-source",
        )

        ExportRecord._base_manager.filter(pk=opportunity_link.pk).update(
            opportunity=self.foreign_opportunity
        )
        foreign_job_id = foreign_job_source.job_id
        ExportRecord._base_manager.filter(pk=foreign_job_source.pk).update(
            job=None
        )
        ExportRecord._base_manager.filter(pk=job_link.pk).update(
            job_id=foreign_job_id
        )
        ExportRecord._base_manager.filter(pk=retry_link.pk).update(
            retry_of=foreign_retry_source
        )
        ExportRecord._base_manager.filter(pk=requester_link.pk).update(
            requested_by=self.foreign_owner
        )
        type(job_creator_link.job)._base_manager.filter(
            pk=job_creator_link.job_id
        ).update(created_by=self.foreign_owner)
        ExportRecord._base_manager.filter(
            pk=foreign_approver_link.pk
        ).update(
            approved_by=self.foreign_owner,
            approved_at=timezone.now(),
        )
        ExportRecord._base_manager.filter(pk=team_approver_link.pk).update(
            approved_by=self.team_member,
            approved_at=timezone.now(),
        )

        corrupted_ids = {
            str(opportunity_link.pk),
            str(job_link.pk),
            str(retry_link.pk),
            str(requester_link.pk),
            str(job_creator_link.pk),
            str(foreign_approver_link.pk),
            str(team_approver_link.pk),
        }
        listed = self.client.get(reverse("export-list"))
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertTrue(
            corrupted_ids.isdisjoint(
                {item["id"] for item in listed.data}
            )
        )

        for export_id in corrupted_ids:
            with self.subTest(export_id=export_id):
                response = self.client.get(
                    reverse("export-detail", args=[export_id])
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_404_NOT_FOUND,
                )
                self.assertNotIn(
                    self.foreign_owner.email,
                    str(getattr(response, "data", "")),
                )
                self.assertNotIn(
                    self.foreign_opportunity.name,
                    str(getattr(response, "data", "")),
                )

        jobs = self.client.get(reverse("job-list"))
        self.assertEqual(jobs.status_code, status.HTTP_200_OK)
        self.assertNotIn(
            str(job_creator_link.job_id),
            {item["id"] for item in jobs.data},
        )
        self.assertNotIn(
            self.foreign_owner.email,
            str(jobs.data),
        )
        self.authenticate(self.viewer)
        viewer_jobs = self.client.get(reverse("job-list"))
        self.assertEqual(viewer_jobs.status_code, status.HTTP_200_OK)
        self.assertTrue(
            {
                str(requester_link.job_id),
                str(job_creator_link.job_id),
            }.isdisjoint({item["id"] for item in viewer_jobs.data})
        )
        self.authenticate(self.owner)

    def test_removed_member_export_history_remains_visible_to_owner(self):
        export = self.complete(
            self.create_csv_service(
                actor=self.team_member,
                key="removed-member-history",
            )
        )
        requester_email = self.team_member.email
        Membership.objects.get(user=self.team_member).delete()

        listed = self.client.get(reverse("export-list"))
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        serialized = next(
            item for item in listed.data if item["id"] == str(export.pk)
        )
        self.assertEqual(serialized["requested_by_email"], requester_email)
        self.assertEqual(
            serialized["job"]["created_by_email"],
            requester_email,
        )
        downloaded = self.client.get(
            reverse("export-download", args=[export.pk])
        )
        self.assertEqual(downloaded.status_code, status.HTTP_200_OK)

    def test_cross_workspace_opportunity_and_unsupported_fields_are_rejected(self):
        cross_workspace = self.client.post(
            reverse("export-list"),
            {
                "export_type": ExportRecord.Type.OPPORTUNITY_SUMMARY,
                "opportunity": str(self.foreign_opportunity.pk),
                "idempotency_key": "cross-workspace-report",
            },
            format="json",
        )
        self.assertEqual(
            cross_workspace.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertNotIn(
            self.foreign_opportunity.name,
            str(cross_workspace.data),
        )
        Opportunity._base_manager.filter(pk=self.opportunity.pk).update(
            owner=self.foreign_owner.membership
        )
        malformed_graph = self.client.post(
            reverse("export-list"),
            {
                "export_type": ExportRecord.Type.OPPORTUNITY_SUMMARY,
                "opportunity": str(self.opportunity.pk),
                "idempotency_key": "malformed-tenant-graph",
            },
            format="json",
        )
        self.assertEqual(
            malformed_graph.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(
            malformed_graph.data["code"],
            "invalid_export_tenant_graph",
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization,
                actor=self.owner,
                event_type="export.access_blocked",
                metadata__reason="invalid_export_tenant_graph",
            ).exists()
        )
        Opportunity._base_manager.filter(pk=self.opportunity.pk).update(
            owner=self.owner.membership
        )
        unexpected = self.client.post(
            reverse("export-list"),
            {
                "export_type": ExportRecord.Type.OPPORTUNITY_CSV,
                "filters": {},
                "idempotency_key": "unexpected-field",
                "storage_key": "public/escape.csv",
            },
            format="json",
        )
        self.assertEqual(
            unexpected.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertFalse(
            ExportRecord.objects.filter(
                organization=self.organization,
                idempotency_key="unexpected-field",
            ).exists()
        )

    def test_export_filters_and_status_lists_remain_tenant_scoped(self):
        current = self.complete(
            self.create_csv_service(key="filter-current")
        )
        other = self.create_csv_service(key="filter-queued")
        responses = (
            self.client.get(
                reverse("export-list"),
                {"status": ExportRecord.Status.COMPLETED},
            ),
            self.client.get(
                reverse("export-list"),
                {"export_type": ExportRecord.Type.OPPORTUNITY_CSV},
            ),
        )
        self.assertEqual(
            [item["id"] for item in responses[0].data],
            [str(current.pk)],
        )
        self.assertEqual(
            {item["id"] for item in responses[1].data},
            {str(current.pk), str(other.pk)},
        )
        invalid = self.client.get(
            reverse("export-list"),
            {"status": "not-a-status"},
        )
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)
