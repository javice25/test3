import csv
import io
import tempfile
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.test import APIClient

from core.ai_services import create_ai_analysis
from core.exports.storage import ExportStorageError, get_export_storage
from core.job_services import (
    IdempotencyConflict,
    JobStateConflict,
    begin_job_attempt,
    fail_job,
)
from core.models import (
    AuditEvent,
    ExportRecord,
    Job,
    Membership,
    Opportunity,
    OpportunityAssignment,
    Parcel,
)
from core.opportunity_search import opportunity_search_queryset
from core.report_services import (
    ExportConflict,
    approve_export,
    build_csv_request_snapshot,
    cancel_export,
    cleanup_expired_export_artifacts,
    create_export,
    execute_export_job,
    generate_csv_bytes,
    open_export,
    retry_export,
)
from core.tasks import execute_job

from .helpers import (
    rent_scenario_payload,
    verified_user,
    workspace_for,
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
    EXPORT_RETENTION_DAYS=30,
    EXPORT_CLEANUP_BATCH_SIZE=100,
    EXPORT_MAX_CSV_ROWS=10000,
    EXPORT_STORAGE_ADAPTER_CLASS=(
        "core.exports.storage.LocalExportStorageAdapter"
    ),
)
class ReportExportCoreTests(TestCase):
    def setUp(self):
        self.storage_directory = tempfile.TemporaryDirectory()
        self.storage_settings = override_settings(
            EXPORT_LOCAL_STORAGE_ROOT=self.storage_directory.name,
        )
        self.storage_settings.enable()

        self.owner = verified_user(
            "reports-owner@example.com",
            first_name="Olivia",
            last_name="Owner",
        )
        self.organization = workspace_for(
            self.owner,
            "Reports Development",
        )
        self.owner_membership = self.owner.membership
        self.team_member = verified_user(
            "reports-team@example.com",
            first_name="Taylor",
            last_name="Team",
        )
        self.team_membership = Membership.objects.create(
            organization=self.organization,
            user=self.team_member,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("reports-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.opportunity = self.make_opportunity(
            "Cedar Ridge",
            code="CEDAR-001",
        )

    def tearDown(self):
        self.storage_settings.disable()
        self.storage_directory.cleanup()
        super().tearDown()

    def make_opportunity(
        self,
        name,
        *,
        code=None,
        city="Austin",
        state="TX",
        county="Travis",
        status=Opportunity.Status.ACTIVE,
        asking_price="1450000.00",
        organization=None,
        actor=None,
    ):
        organization = organization or self.organization
        actor = actor or self.owner
        owner = Membership.objects.get(
            organization=organization,
            user=actor,
        )
        opportunity = Opportunity.objects.create(
            organization=organization,
            code=code or f"EXP-{uuid.uuid4().hex[:8]}",
            name=name,
            description="Saved development opportunity.",
            status=status,
            current_stage=1,
            created_by=actor,
            owner=owner,
            target_date=timezone.localdate() + timedelta(days=90),
        )
        Parcel.objects.create(
            opportunity=opportunity,
            name=f"{name} Parcel",
            address_line1="1250 Cedar Avenue",
            address_line2="",
            city=city,
            state=state,
            postal_code="78701",
            county=county,
            parcel_number=f"APN-{uuid.uuid4().hex[:8]}",
            lot_size_acres="8.2500",
            asking_price=asking_price,
            zoning_code="SF-3",
            notes="Entered manually.",
        )
        return opportunity

    def execute_export(self, export):
        result = execute_job.apply(
            args=[str(export.job_id)],
            throw=False,
        )
        self.assertTrue(result.successful(), result.result)
        export.refresh_from_db()
        export.job.refresh_from_db()
        self.assertEqual(export.status, ExportRecord.Status.COMPLETED)
        self.assertEqual(export.job.status, Job.Status.COMPLETED)
        return export

    def complete_ai_analysis(self, opportunity=None):
        opportunity = opportunity or self.opportunity
        analysis, created = create_ai_analysis(
            opportunity=opportunity,
            actor=self.owner,
            idempotency_key=f"report-ai-{uuid.uuid4()}",
            enqueue=False,
        )
        self.assertTrue(created)
        result = execute_job.apply(
            args=[str(analysis.job_id)],
            throw=False,
        )
        self.assertTrue(result.successful(), result.result)
        analysis.refresh_from_db()
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.selected_ai_analysis_id, analysis.pk)
        return analysis

    def approve_financial_scenario(self, opportunity=None):
        opportunity = opportunity or self.opportunity
        client = APIClient()
        client.force_authenticate(self.owner)

        response = client.post(
            reverse("opportunity-advance", args=[opportunity.pk]),
            {"from_stage": 1},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.complete_ai_analysis(opportunity)
        for sequence in (2, 3):
            response = client.post(
                reverse(
                    "opportunity-submit-approval",
                    args=[opportunity.pk, sequence],
                ),
                {},
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
            response = client.post(
                reverse(
                    "opportunity-approve-approval",
                    args=[opportunity.pk, sequence],
                ),
                {
                    "comment": "Approved for report testing.",
                    "confirm_self_approval": True,
                },
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
            response = client.post(
                reverse("opportunity-advance", args=[opportunity.pk]),
                {"from_stage": sequence},
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)

        created = client.post(
            reverse("financial-scenario-list"),
            rent_scenario_payload(
                opportunity.pk,
                name="Owner-approved rent plan",
            ),
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        scenario_id = created.data["id"]
        for action, body in (
            ("select", {}),
            ("submit", {}),
            (
                "approve",
                {
                    "comment": "Approved assumptions.",
                    "confirm_self_approval": True,
                },
            ),
        ):
            response = client.post(
                reverse(
                    f"financial-scenario-{action}",
                    args=[scenario_id],
                ),
                body,
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
        opportunity.refresh_from_db()
        return opportunity.selected_financial_scenario

    def event_types(self, export):
        return list(
            AuditEvent.objects.filter(
                organization=export.organization,
                object_type="core.exportrecord",
                object_id=str(export.pk),
            )
            .order_by("occurred_at", "pk")
            .values_list("event_type", flat=True)
        )

    def test_csv_snapshot_matches_search_filters_order_and_all_rows(self):
        OpportunityAssignment.objects.create(
            organization=self.organization,
            opportunity=self.opportunity,
            membership=self.team_membership,
        )
        matching = [
            self.make_opportunity(
                f"=HYPERLINK(\"https://invalid/{index}\")",
                code=f"MATCH-{index:02d}",
                asking_price=str(100000 + index),
            )
            for index in range(14)
        ]
        for opportunity in matching:
            OpportunityAssignment.objects.create(
                organization=self.organization,
                opportunity=opportunity,
                membership=self.team_membership,
            )
        self.make_opportunity(
            "Wrong state",
            state="CA",
            county="Los Angeles",
        )
        archived = self.make_opportunity(
            "Archived match",
            status=Opportunity.Status.ARCHIVED,
        )
        OpportunityAssignment.objects.create(
            organization=self.organization,
            opportunity=archived,
            membership=self.team_membership,
        )

        foreign_owner = verified_user("foreign-reports@example.com")
        foreign_org = workspace_for(foreign_owner, "Foreign Reports")
        self.make_opportunity(
            "Foreign match",
            organization=foreign_org,
            actor=foreign_owner,
        )

        filters = {
            "state": "tx",
            "county": "Travis",
            "assigned": str(self.team_membership.pk),
            "archive_state": "active",
            "ordering": "name",
        }
        expected_ids = [
            str(item.pk)
            for item in opportunity_search_queryset(
                organization=self.organization,
                actor=self.owner,
                params=filters,
            )
        ]
        snapshot = build_csv_request_snapshot(
            organization=self.organization,
            actor=self.owner,
            filters=filters,
        )

        self.assertEqual(snapshot["filters"]["state"], "TX")
        self.assertEqual(snapshot["row_count"], 15)
        self.assertEqual(
            [row["opportunity_id"] for row in snapshot["rows"]],
            expected_ids,
        )
        self.assertNotIn(str(archived.pk), expected_ids)
        content = generate_csv_bytes(snapshot)
        rows = list(
            csv.DictReader(
                io.StringIO(content.decode("utf-8-sig"))
            )
        )
        self.assertEqual(
            [row["opportunity_id"] for row in rows],
            expected_ids,
        )
        formula_rows = [
            row for row in rows if row["opportunity_name"].startswith("'=")
        ]
        self.assertEqual(len(formula_rows), 14)
        self.assertTrue(
            all(
                row["realized_values_status"]
                == "Not recorded in Paid Beta"
                for row in rows
            )
        )

    def test_csv_preserves_approved_state_for_non_special_approval_gate(self):
        client = APIClient()
        client.force_authenticate(self.owner)
        response = client.post(
            reverse("opportunity-advance", args=[self.opportunity.pk]),
            {"from_stage": 1},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.complete_ai_analysis()
        for sequence in (2, 3):
            response = client.post(
                reverse(
                    "opportunity-submit-approval",
                    args=[self.opportunity.pk, sequence],
                ),
                {},
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
            response = client.post(
                reverse(
                    "opportunity-approve-approval",
                    args=[self.opportunity.pk, sequence],
                ),
                {
                    "comment": "Approved for CSV state testing.",
                    "confirm_self_approval": True,
                },
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
            if sequence == 2:
                response = client.post(
                    reverse(
                        "opportunity-advance",
                        args=[self.opportunity.pk],
                    ),
                    {"from_stage": sequence},
                    format="json",
                )
                self.assertEqual(response.status_code, 200, response.data)

        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.current_stage, 3)
        snapshot = build_csv_request_snapshot(
            organization=self.organization,
            actor=self.owner,
            filters={"q": self.opportunity.code},
        )
        self.assertEqual(snapshot["row_count"], 1)
        self.assertEqual(
            snapshot["rows"][0]["current_stage_approval_state"],
            "approved",
        )

    def test_all_six_export_types_generate_private_valid_artifacts(self):
        self.approve_financial_scenario()
        exports = []
        for export_type in ExportRecord.Type.values:
            export, created = create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=export_type,
                opportunity_id=(
                    None
                    if export_type == ExportRecord.Type.OPPORTUNITY_CSV
                    else self.opportunity.pk
                ),
                filters=(
                    {"ordering": "name"}
                    if export_type == ExportRecord.Type.OPPORTUNITY_CSV
                    else {}
                ),
                idempotency_key=f"all-types-{export_type}",
                enqueue=False,
            )
            self.assertTrue(created)
            exports.append(self.execute_export(export))

        self.assertEqual(len(exports), 6)
        for export in exports:
            with self.subTest(export_type=export.export_type):
                self.assertTrue(export.storage_key.startswith(
                    f"organizations/{self.organization.pk}/exports/"
                ))
                self.assertNotIn(export.filename, export.storage_key)
                with get_export_storage().open(export.storage_key) as stored:
                    content = stored.read()
                self.assertEqual(len(content), export.size_bytes)
                if export.file_format == ExportRecord.FileFormat.PDF:
                    self.assertTrue(content.startswith(b"%PDF-"))
                    self.assertIn(b"%%EOF", content[-2048:])
                    self.assertNotIn(b"/JavaScript", content)
                    self.assertNotIn(b"/JS ", content)
                else:
                    self.assertTrue(content.startswith(b"\xef\xbb\xbf"))
                self.assertEqual(
                    self.event_types(export),
                    ["export.created", "export.completed"],
                )

    def test_pdf_prerequisites_and_snapshot_are_point_in_time(self):
        with self.assertRaises(ExportConflict) as analysis_error:
            create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=ExportRecord.Type.AI_ANALYSIS,
                opportunity_id=self.opportunity.pk,
                idempotency_key="ai-prerequisite",
                enqueue=False,
            )
        self.assertEqual(
            analysis_error.exception.code,
            "completed_ai_analysis_required",
        )
        with self.assertRaises(ExportConflict) as finance_error:
            create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=(
                    ExportRecord.Type.APPROVED_FINANCIAL_SCENARIO
                ),
                opportunity_id=self.opportunity.pk,
                idempotency_key="finance-prerequisite",
                enqueue=False,
            )
        self.assertEqual(
            finance_error.exception.code,
            "approved_financial_scenario_required",
        )

        export, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_SUMMARY,
            opportunity_id=self.opportunity.pk,
            idempotency_key="point-in-time",
            enqueue=False,
        )
        snapshot_name = export.request_snapshot["opportunity"]["name"]
        self.opportunity.name = "Changed after request"
        self.opportunity.save(update_fields=["name", "updated_at"])
        self.execute_export(export)
        export.refresh_from_db()
        self.assertEqual(
            export.request_snapshot["opportunity"]["name"],
            snapshot_name,
        )
        self.assertEqual(
            export.request_snapshot["value_basis"],
            {
                "projected": (
                    "Planning assumptions that are not approvals or results."
                ),
                "approved_projected": (
                    "Projected values from a current Owner-approved scenario."
                ),
                "realized": "Not recorded in the Paid Beta.",
            },
        )

    def test_idempotency_conflict_and_manual_retry_preserve_history(self):
        export, created = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={"state": "TX"},
            idempotency_key="same-export",
            enqueue=False,
        )
        self.assertTrue(created)
        replay, created = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={"state": "TX"},
            idempotency_key="same-export",
            enqueue=False,
        )
        self.assertFalse(created)
        self.assertEqual(replay.pk, export.pk)
        self.assertEqual(
            self.event_types(export).count("export.created"),
            1,
        )
        with self.assertRaises(IdempotencyConflict):
            create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=ExportRecord.Type.OPPORTUNITY_CSV,
                filters={"state": "CA"},
                idempotency_key="same-export",
                enqueue=False,
            )

        begin_job_attempt(export.job_id)
        fail_job(
            export.job_id,
            code="safe_generation_failure",
            message="The export could not be generated.",
        )
        export.refresh_from_db()
        self.assertEqual(export.status, ExportRecord.Status.FAILED)
        retry, created = retry_export(
            export=export,
            actor=self.team_member,
            idempotency_key="same-export-retry",
            enqueue=False,
        )
        self.assertTrue(created)
        self.assertEqual(retry.retry_of_id, export.pk)
        self.assertEqual(export.status, ExportRecord.Status.FAILED)
        self.execute_export(retry)
        self.assertTrue(ExportRecord.objects.filter(pk=export.pk).exists())
        self.assertIn("export.failed", self.event_types(export))
        self.assertEqual(
            self.event_types(retry),
            [
                "export.created",
                "export.retry_created",
                "export.completed",
            ],
        )

    def test_storage_retry_is_bounded_and_audited(self):
        export, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={},
            idempotency_key="automatic-retry",
            enqueue=False,
        )
        real_storage = get_export_storage()

        class FailsOnceStorage:
            def __init__(self):
                self.calls = 0

            def save(self, storage_key, content):
                self.calls += 1
                if self.calls == 1:
                    raise ExportStorageError("temporary storage failure")
                return real_storage.save(storage_key, content)

            def open(self, storage_key):
                return real_storage.open(storage_key)

            def cleanup_unreferenced(self, storage_key):
                return real_storage.cleanup_unreferenced(storage_key)

        storage = FailsOnceStorage()
        with patch(
            "core.report_services.get_export_storage",
            return_value=storage,
        ):
            result = execute_job.apply(
                args=[str(export.job_id)],
                throw=False,
            )
        self.assertTrue(result.successful(), result.result)
        export.refresh_from_db()
        self.assertEqual(export.status, ExportRecord.Status.COMPLETED)
        self.assertEqual(storage.calls, 2)
        self.assertIn("export.retry", self.event_types(export))
        self.assertEqual(export.job.attempts, 2)

    def test_cancellation_expiry_and_tamper_fail_safely(self):
        cancelled, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={},
            idempotency_key="cancel-export",
            enqueue=False,
        )
        cancel_export(export=cancelled, actor=self.team_member)
        cancelled.refresh_from_db()
        self.assertEqual(cancelled.status, ExportRecord.Status.CANCELLED)
        self.assertIn("export.cancelled", self.event_types(cancelled))
        ignored = execute_job.apply(
            args=[str(cancelled.job_id)],
            throw=False,
        )
        self.assertTrue(ignored.successful(), ignored.result)
        cancelled.refresh_from_db()
        self.assertEqual(cancelled.status, ExportRecord.Status.CANCELLED)

        expired, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={},
            idempotency_key="expire-export",
            enqueue=False,
        )
        self.execute_export(expired)
        stored_path = Path(self.storage_directory.name).joinpath(
            *expired.storage_key.split("/")
        )
        self.assertTrue(stored_path.exists())
        ExportRecord._base_manager.filter(pk=expired.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        result = cleanup_expired_export_artifacts()
        expired.refresh_from_db()
        self.assertEqual(result["exports_expired"], 1)
        self.assertEqual(expired.status, ExportRecord.Status.EXPIRED)
        self.assertIsNone(expired.storage_key)
        self.assertFalse(stored_path.exists())
        with self.assertRaises(ExportConflict):
            open_export(export=expired, actor=self.owner)
        self.assertIn("export.expired", self.event_types(expired))

        tampered, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={},
            idempotency_key="tamper-export",
            enqueue=False,
        )
        self.execute_export(tampered)
        tampered_path = Path(self.storage_directory.name).joinpath(
            *tampered.storage_key.split("/")
        )
        tampered_path.write_bytes(b"changed after generation")
        with self.assertRaises(ExportConflict) as error:
            open_export(export=tampered, actor=self.owner)
        self.assertEqual(error.exception.code, "export_integrity_failed")

    def test_export_and_job_finalize_atomically_before_cancel(self):
        export, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={},
            idempotency_key="finalized-cancel-race",
            enqueue=False,
        )
        running_job = begin_job_attempt(export.job_id)
        execute_export_job(running_job)
        export.refresh_from_db()
        export.job.refresh_from_db()
        self.assertEqual(export.status, ExportRecord.Status.COMPLETED)
        self.assertEqual(export.job.status, Job.Status.COMPLETED)

        with self.assertRaises(JobStateConflict) as error:
            cancel_export(export=export, actor=self.team_member)

        self.assertEqual(error.exception.code, "job_not_cancellable")
        export.refresh_from_db()
        export.job.refresh_from_db()
        self.assertEqual(export.status, ExportRecord.Status.COMPLETED)
        self.assertEqual(export.job.status, Job.Status.COMPLETED)
        self.assertIsNone(export.job.cancelled_at)
        self.assertNotIn("export.cancelled", self.event_types(export))
        self.assertFalse(
            AuditEvent.objects.filter(
                organization=self.organization,
                event_type="job.cancelled",
                object_id=str(export.job_id),
            ).exists()
        )

    def test_expiry_cleanup_failure_is_counted_and_download_fails_safely(self):
        export, _ = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={},
            idempotency_key="expiry-cleanup-failure",
            enqueue=False,
        )
        self.execute_export(export)
        ExportRecord._base_manager.filter(pk=export.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        export.refresh_from_db()
        original_storage_key = export.storage_key

        class CleanupFailsStorage:
            def cleanup_unreferenced(self, storage_key):
                raise ExportStorageError("temporary cleanup failure")

        with patch(
            "core.report_services.get_export_storage",
            return_value=CleanupFailsStorage(),
        ):
            result = cleanup_expired_export_artifacts()
            with self.assertRaises(ExportConflict) as error:
                open_export(export=export, actor=self.owner)

        self.assertEqual(result["exports_expired"], 0)
        self.assertEqual(result["cleanup_failures"], 1)
        self.assertEqual(
            error.exception.code,
            "export_expiry_cleanup_failed",
        )
        export.refresh_from_db()
        self.assertEqual(export.status, ExportRecord.Status.COMPLETED)
        self.assertEqual(export.storage_key, original_storage_key)
        self.assertNotIn("export.expired", self.event_types(export))

    def test_owner_approval_controls_viewer_access_and_is_audited(self):
        export, _ = create_export(
            organization=self.organization,
            actor=self.team_member,
            export_type=ExportRecord.Type.OPPORTUNITY_CSV,
            filters={},
            idempotency_key="viewer-approval",
            enqueue=False,
        )
        self.execute_export(export)
        export.approved_by = self.team_member
        export.approved_at = timezone.now()
        with self.assertRaises(ValidationError):
            export.save(update_fields=["approved_by", "approved_at"])
        export.refresh_from_db()
        with self.assertRaises(PermissionDenied):
            open_export(export=export, actor=self.viewer)
        with self.assertRaises(PermissionDenied):
            approve_export(export=export, actor=self.team_member)

        export, created = approve_export(
            export=export,
            actor=self.owner,
        )
        self.assertTrue(created)
        download = open_export(export=export, actor=self.viewer)
        self.assertGreater(len(download.stream.read()), 0)
        export.refresh_from_db()
        self.assertEqual(export.approved_by_id, self.owner.pk)
        self.assertIn("export.approved", self.event_types(export))
        self.assertIn("export.downloaded", self.event_types(export))

    def test_workspace_isolation_applies_to_snapshots_and_service_roles(self):
        foreign_owner = verified_user("other-export-owner@example.com")
        foreign_org = workspace_for(foreign_owner, "Other Export Workspace")
        foreign_opportunity = self.make_opportunity(
            "Foreign Opportunity",
            organization=foreign_org,
            actor=foreign_owner,
        )
        with self.assertRaises(PermissionDenied):
            create_export(
                organization=foreign_org,
                actor=self.owner,
                export_type=ExportRecord.Type.OPPORTUNITY_CSV,
                filters={},
                idempotency_key="foreign-create",
                enqueue=False,
            )
        with self.assertRaises(serializers.ValidationError):
            create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=ExportRecord.Type.OPPORTUNITY_SUMMARY,
                opportunity_id=foreign_opportunity.pk,
                idempotency_key="foreign-opportunity",
                enqueue=False,
            )

        snapshot = build_csv_request_snapshot(
            organization=self.organization,
            actor=self.owner,
            filters={"archive_state": "all"},
        )
        self.assertNotIn(
            str(foreign_opportunity.pk),
            {row["opportunity_id"] for row in snapshot["rows"]},
        )

    def test_snapshot_rejects_corrupted_cross_workspace_relationships(self):
        foreign_owner = verified_user("corrupt-export-owner@example.com")
        foreign_org = workspace_for(
            foreign_owner,
            "Corrupt Export Workspace",
        )
        foreign_opportunity = self.make_opportunity(
            "Corrupt Foreign Opportunity",
            organization=foreign_org,
            actor=foreign_owner,
        )

        owner_opportunity = self.make_opportunity(
            "Corrupt Owner Relationship",
            code="CORRUPT-OWNER",
        )
        Opportunity._base_manager.filter(pk=owner_opportunity.pk).update(
            owner=foreign_owner.membership
        )
        with self.assertRaises(ExportConflict) as owner_error:
            build_csv_request_snapshot(
                organization=self.organization,
                actor=self.owner,
                filters={"q": owner_opportunity.code},
            )
        self.assertEqual(
            owner_error.exception.code,
            "invalid_export_tenant_graph",
        )
        Opportunity._base_manager.filter(pk=owner_opportunity.pk).update(
            owner=self.owner_membership
        )

        scenario = self.approve_financial_scenario()
        type(scenario)._base_manager.filter(pk=scenario.pk).update(
            organization=foreign_org,
            opportunity=foreign_opportunity,
        )
        with self.assertRaises(ExportConflict) as scenario_error:
            build_csv_request_snapshot(
                organization=self.organization,
                actor=self.owner,
                filters={"q": self.opportunity.code},
            )
        self.assertEqual(
            scenario_error.exception.code,
            "invalid_export_tenant_graph",
        )
        type(scenario)._base_manager.filter(pk=scenario.pk).update(
            organization=self.organization,
            opportunity=self.opportunity,
        )

        finance_approval = self.opportunity.approvals.filter(
            stage_record__sequence=4
        ).first()
        type(finance_approval)._base_manager.filter(
            pk=finance_approval.pk
        ).update(organization=foreign_org)
        with self.assertRaises(ExportConflict) as approval_error:
            create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=ExportRecord.Type.OPPORTUNITY_SUMMARY,
                opportunity_id=self.opportunity.pk,
                idempotency_key="corrupt-approval-graph",
                enqueue=False,
            )
        self.assertEqual(
            approval_error.exception.code,
            "invalid_export_tenant_graph",
        )
        type(finance_approval)._base_manager.filter(
            pk=finance_approval.pk
        ).update(organization=self.organization)
        original_requester_id = finance_approval.requested_by_id
        type(finance_approval)._base_manager.filter(
            pk=finance_approval.pk
        ).update(requested_by=foreign_owner)
        with self.assertRaises(ExportConflict) as actor_error:
            create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=ExportRecord.Type.OPPORTUNITY_SUMMARY,
                opportunity_id=self.opportunity.pk,
                idempotency_key="corrupt-approval-actor",
                enqueue=False,
            )
        self.assertEqual(
            actor_error.exception.code,
            "invalid_export_tenant_graph",
        )
        type(finance_approval)._base_manager.filter(
            pk=finance_approval.pk
        ).update(requested_by_id=original_requester_id)

        analysis_opportunity = self.make_opportunity(
            "Corrupt AI Relationship",
            code="CORRUPT-AI",
        )
        analysis_client = APIClient()
        analysis_client.force_authenticate(self.owner)
        response = analysis_client.post(
            reverse("opportunity-advance", args=[analysis_opportunity.pk]),
            {"from_stage": 1},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        analysis = self.complete_ai_analysis(analysis_opportunity)
        type(analysis)._base_manager.filter(pk=analysis.pk).update(
            organization=foreign_org,
            opportunity=foreign_opportunity,
        )
        with self.assertRaises(ExportConflict) as analysis_error:
            create_export(
                organization=self.organization,
                actor=self.owner,
                export_type=ExportRecord.Type.AI_ANALYSIS,
                opportunity_id=analysis_opportunity.pk,
                idempotency_key="corrupt-analysis-graph",
                enqueue=False,
            )
        self.assertEqual(
            analysis_error.exception.code,
            "invalid_export_tenant_graph",
        )

    def test_ownerless_opportunity_can_be_exported(self):
        ownerless = self.make_opportunity(
            "Ownerless Opportunity",
            code="OWNERLESS-001",
        )
        Opportunity._base_manager.filter(pk=ownerless.pk).update(owner=None)

        csv_snapshot = build_csv_request_snapshot(
            organization=self.organization,
            actor=self.owner,
            filters={"q": ownerless.code},
        )
        self.assertEqual(csv_snapshot["row_count"], 1)
        self.assertEqual(
            csv_snapshot["rows"][0]["opportunity_owner"],
            "",
        )
        report, created = create_export(
            organization=self.organization,
            actor=self.owner,
            export_type=ExportRecord.Type.OPPORTUNITY_SUMMARY,
            opportunity_id=ownerless.pk,
            idempotency_key="ownerless-report",
            enqueue=False,
        )
        self.assertTrue(created)
        self.execute_export(report)
        self.assertEqual(report.status, ExportRecord.Status.COMPLETED)
