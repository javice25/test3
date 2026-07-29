from unittest.mock import patch

from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.models import AuditEvent, Job, Membership

from .helpers import verified_user, workspace_for


class BackgroundJobApiTests(APITestCase):
    def setUp(self):
        self.owner_a = verified_user("owner-a@example.com")
        self.organization_a = workspace_for(
            self.owner_a,
            "Northstar Development",
        )
        self.team_a = verified_user("team-a@example.com")
        Membership.objects.create(
            organization=self.organization_a,
            user=self.team_a,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer_a = verified_user("viewer-a@example.com")
        Membership.objects.create(
            organization=self.organization_a,
            user=self.viewer_a,
            role=Membership.Role.VIEWER,
        )

        self.owner_b = verified_user("owner-b@example.com")
        self.organization_b = workspace_for(
            self.owner_b,
            "Westlake Development",
        )

        self.client.force_authenticate(self.owner_a)

    def job_payload(
        self,
        *,
        job_type=Job.Type.TRANSACTIONAL_EMAIL,
        idempotency_key="generic-email-opportunity-101",
        related_resource_type="opportunity",
        related_resource_id="101",
    ):
        return {
            "job_type": job_type,
            "idempotency_key": idempotency_key,
            "related_resource_type": related_resource_type,
            "related_resource_id": related_resource_id,
        }

    def create_job(self, **overrides):
        response = self.client.post(
            reverse("job-list"),
            self.job_payload(**overrides),
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )
        return response

    def test_job_is_persistent_and_survives_a_new_browser_session(self):
        created = self.create_job()
        self.assertFalse(created.data["idempotent_replay"])
        self.assertEqual(created.data["status"], Job.Status.QUEUED)
        self.assertEqual(created.data["attempts"], 0)
        self.assertEqual(created.data["progress"], 0)
        self.assertEqual(created.data["allowed_actions"], ["cancel"])
        self.assertNotIn("request_fingerprint", created.data)
        self.assertNotIn("task_id", created.data)
        self.assertNotIn("organization", created.data)

        persisted = Job.objects.get(pk=created.data["id"])
        self.assertEqual(persisted.organization, self.organization_a)
        self.assertEqual(persisted.created_by, self.owner_a)

        refreshed_browser = APIClient()
        refreshed_browser.force_authenticate(self.owner_a)
        detail = refreshed_browser.get(
            reverse("job-detail", args=[persisted.pk])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["id"], str(persisted.pk))
        self.assertEqual(detail.data["status"], Job.Status.QUEUED)

        listing = refreshed_browser.get(reverse("job-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual([item["id"] for item in listing.data], [str(persisted.pk)])

    def test_idempotent_replay_returns_one_job_and_conflict_is_safe(self):
        first = self.create_job()
        replay = self.client.post(
            reverse("job-list"),
            self.job_payload(),
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_200_OK, replay.data)
        self.assertTrue(replay.data["idempotent_replay"])
        self.assertEqual(replay.data["id"], first.data["id"])
        self.assertEqual(
            Job.objects.filter(organization=self.organization_a).count(),
            1,
        )
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="job.created",
            ).count(),
            1,
        )

        conflict_payload = self.job_payload(related_resource_id="202")
        conflict = self.client.post(
            reverse("job-list"),
            conflict_payload,
            format="json",
        )
        self.assertEqual(
            conflict.status_code,
            status.HTTP_409_CONFLICT,
            conflict.data,
        )
        self.assertEqual(conflict.data["code"], "idempotency_conflict")
        self.assertNotIn("fingerprint", str(conflict.data).lower())
        self.assertEqual(
            Job.objects.filter(organization=self.organization_a).count(),
            1,
        )

    def test_same_idempotency_key_is_isolated_by_workspace(self):
        first = self.create_job()
        self.client.force_authenticate(self.owner_b)
        second = self.client.post(
            reverse("job-list"),
            self.job_payload(),
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED, second.data)
        self.assertNotEqual(first.data["id"], second.data["id"])
        self.assertEqual(Job.objects.count(), 2)

    def test_owner_and_team_member_create_but_viewer_is_read_only(self):
        self.create_job(idempotency_key="owner-job")

        self.client.force_authenticate(self.team_a)
        team_created = self.client.post(
            reverse("job-list"),
            self.job_payload(
                job_type=Job.Type.TRANSACTIONAL_EMAIL,
                idempotency_key="team-job",
            ),
            format="json",
        )
        self.assertEqual(
            team_created.status_code,
            status.HTTP_201_CREATED,
            team_created.data,
        )

        self.client.force_authenticate(self.viewer_a)
        listing = self.client.get(reverse("job-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(len(listing.data), 2)
        self.assertTrue(
            all(item["allowed_actions"] == [] for item in listing.data)
        )
        denied = self.client.post(
            reverse("job-list"),
            self.job_payload(
                job_type=Job.Type.MALWARE_SCANNING,
                idempotency_key="viewer-job",
            ),
            format="json",
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(
            Job.objects.filter(idempotency_key="viewer-job").exists()
        )

    def test_create_validates_type_key_and_related_resource_pair(self):
        dedicated_ai_endpoint = self.client.post(
            reverse("job-list"),
            self.job_payload(
                job_type=Job.Type.AI_ANALYSIS,
                idempotency_key="generic-ai-job",
            ),
            format="json",
        )
        self.assertEqual(
            dedicated_ai_endpoint.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("job_type", dedicated_ai_endpoint.data)
        self.assertFalse(
            Job.objects.filter(idempotency_key="generic-ai-job").exists()
        )

        dedicated_document_endpoint = self.client.post(
            reverse("job-list"),
            self.job_payload(
                job_type=Job.Type.MALWARE_SCANNING,
                idempotency_key="generic-malware-job",
            ),
            format="json",
        )
        self.assertEqual(
            dedicated_document_endpoint.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("job_type", dedicated_document_endpoint.data)
        self.assertFalse(
            Job.objects.filter(
                idempotency_key="generic-malware-job"
            ).exists()
        )

        for job_type, idempotency_key in [
            (Job.Type.PDF_GENERATION, "generic-pdf-job"),
            (Job.Type.CSV_EXPORT, "generic-csv-job"),
        ]:
            with self.subTest(job_type=job_type):
                dedicated_export_endpoint = self.client.post(
                    reverse("job-list"),
                    self.job_payload(
                        job_type=job_type,
                        idempotency_key=idempotency_key,
                    ),
                    format="json",
                )
                self.assertEqual(
                    dedicated_export_endpoint.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(
                    "job_type",
                    dedicated_export_endpoint.data,
                )
                self.assertFalse(
                    Job.objects.filter(
                        idempotency_key=idempotency_key
                    ).exists()
                )

        invalid_type = self.client.post(
            reverse("job-list"),
            self.job_payload(job_type="unsupported"),
            format="json",
        )
        self.assertEqual(invalid_type.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("job_type", invalid_type.data)

        blank_key = self.client.post(
            reverse("job-list"),
            self.job_payload(idempotency_key="   "),
            format="json",
        )
        self.assertEqual(blank_key.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("idempotency_key", blank_key.data)

        missing_resource_id = self.client.post(
            reverse("job-list"),
            self.job_payload(related_resource_id=""),
            format="json",
        )
        self.assertEqual(
            missing_resource_id.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("related_resource", missing_resource_id.data)
        self.assertFalse(Job.objects.exists())

    def test_workspace_a_cannot_read_or_cancel_workspace_b_job(self):
        self.client.force_authenticate(self.owner_b)
        foreign = self.create_job(idempotency_key="workspace-b-job")
        foreign_id = foreign.data["id"]

        self.client.force_authenticate(self.owner_a)
        listing = self.client.get(reverse("job-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data, [])

        detail = self.client.get(reverse("job-detail", args=[foreign_id]))
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)
        cancel = self.client.post(
            reverse("job-cancel", args=[foreign_id]),
            {},
            format="json",
        )
        self.assertEqual(cancel.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            Job.objects.get(pk=foreign_id).status,
            Job.Status.QUEUED,
        )

    def test_team_can_safely_cancel_and_viewer_cannot_cancel(self):
        created = self.create_job(idempotency_key="cancel-role-job")
        job_id = created.data["id"]

        self.client.force_authenticate(self.viewer_a)
        denied = self.client.post(
            reverse("job-cancel", args=[job_id]),
            {},
            format="json",
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.team_a)
        cancelled = self.client.post(
            reverse("job-cancel", args=[job_id]),
            {},
            format="json",
        )
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK)
        self.assertEqual(cancelled.data["status"], Job.Status.CANCELLED)
        self.assertIsNotNone(cancelled.data["cancelled_at"])
        self.assertEqual(cancelled.data["allowed_actions"], [])

        replay = self.client.post(
            reverse("job-cancel", args=[job_id]),
            {},
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_200_OK)
        self.assertEqual(replay.data["status"], Job.Status.CANCELLED)
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="job.cancelled",
                object_id=job_id,
            ).count(),
            1,
        )

    def test_running_job_can_be_cooperatively_cancelled(self):
        created = self.create_job(idempotency_key="running-cancel-job")
        job = Job.objects.get(pk=created.data["id"])
        job.status = Job.Status.RUNNING
        job.attempts = 1
        job.progress = 35
        job.save(update_fields=["status", "attempts", "progress"])

        cancelled = self.client.post(
            reverse("job-cancel", args=[job.pk]),
            {},
            format="json",
        )
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK)
        self.assertEqual(cancelled.data["status"], Job.Status.CANCELLED)
        self.assertEqual(cancelled.data["progress"], 35)

    def test_completed_and_failed_jobs_cannot_be_cancelled(self):
        for job_status in [Job.Status.COMPLETED, Job.Status.FAILED]:
            with self.subTest(job_status=job_status):
                created = self.create_job(
                    idempotency_key=f"terminal-{job_status}",
                )
                job = Job.objects.get(pk=created.data["id"])
                job.status = job_status
                job.save(update_fields=["status"])
                response = self.client.post(
                    reverse("job-cancel", args=[job.pk]),
                    {},
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_409_CONFLICT,
                    response.data,
                )
                self.assertEqual(response.data["code"], "job_not_cancellable")

    def test_worker_health_is_tenant_scoped_and_reports_unavailable_safely(self):
        self.create_job(idempotency_key="health-a")
        self.client.force_authenticate(self.owner_b)
        self.create_job(idempotency_key="health-b")

        self.client.force_authenticate(self.owner_a)
        health = self.client.get(reverse("worker-health"))
        self.assertEqual(health.status_code, status.HTTP_200_OK, health.data)
        self.assertEqual(health.data["status"], "healthy")
        self.assertTrue(health.data["eager"])
        self.assertEqual(health.data["jobs"][Job.Status.QUEUED], 1)
        self.assertEqual(sum(health.data["jobs"].values()), 1)
        self.assertNotIn("broker_url", health.data)

        with patch(
            "core.views.queue_health",
            return_value={
                "status": "unavailable",
                "broker_reachable": False,
                "worker_count": 0,
                "queue_configured": True,
                "eager": False,
            },
        ):
            unavailable = self.client.get(reverse("worker-health"))
        self.assertEqual(
            unavailable.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
        self.assertEqual(unavailable.data["status"], "unavailable")
        self.assertNotIn("exception", unavailable.data)

    def test_job_admin_is_read_only_and_includes_queue_health_context(self):
        superuser = verified_user(
            "platform-admin@example.com",
            is_staff=True,
            is_superuser=True,
        )
        request = RequestFactory().get("/admin/core/job/")
        request.user = superuser
        job_admin = admin.site._registry[Job]

        self.assertFalse(job_admin.has_add_permission(request))
        self.assertFalse(job_admin.has_change_permission(request))
        self.assertFalse(job_admin.has_delete_permission(request))
        self.assertIn("status", job_admin.list_display)
        self.assertIn("organization", job_admin.list_display)

        with patch(
            "core.admin.queue_health",
            return_value={
                "status": "healthy",
                "broker_reachable": True,
                "worker_count": 1,
                "queue_configured": True,
                "queue": "buildsight",
                "eager": False,
            },
        ):
            response = job_admin.changelist_view(request)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.context_data["queue_health"]["status"], "healthy")
        self.assertIn(
            "buildsight queue healthy, 1 worker(s)",
            response.context_data["title"],
        )
