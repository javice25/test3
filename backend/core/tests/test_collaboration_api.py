import uuid
from datetime import datetime, timedelta, timezone as datetime_timezone

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.collaboration_services import create_notification
from core.models import (
    AuditEvent,
    Comment,
    Job,
    Membership,
    Notification,
    Task,
)

from .helpers import parcel_payload, verified_user, workspace_for


class CollaborationApiTests(APITestCase):
    def setUp(self):
        self.owner_a = verified_user(
            "collaboration-owner-a@example.com",
            first_name="Owner",
            last_name="A",
        )
        self.organization_a = workspace_for(
            self.owner_a,
            "Collaboration Workspace A",
        )
        self.organization_a.timezone_name = "America/Los_Angeles"
        self.organization_a.save(update_fields=["timezone_name", "updated_at"])
        self.owner_membership_a = self.owner_a.membership

        self.team_a = verified_user(
            "collaboration-team-a@example.com",
            first_name="Team",
            last_name="A",
        )
        self.team_membership_a = Membership.objects.create(
            organization=self.organization_a,
            user=self.team_a,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer_a = verified_user("collaboration-viewer-a@example.com")
        self.viewer_membership_a = Membership.objects.create(
            organization=self.organization_a,
            user=self.viewer_a,
            role=Membership.Role.VIEWER,
        )

        self.owner_b = verified_user("collaboration-owner-b@example.com")
        self.organization_b = workspace_for(
            self.owner_b,
            "Collaboration Workspace B",
        )
        self.owner_membership_b = self.owner_b.membership

        self.opportunity_a = self._create_opportunity(
            self.owner_a,
            "Collaboration Opportunity A",
            "100 Collaboration Avenue",
        )
        self.opportunity_b = self._create_opportunity(
            self.owner_b,
            "Collaboration Opportunity B",
            "200 Collaboration Avenue",
        )
        self.client.force_authenticate(self.owner_a)

    def _create_opportunity(self, actor, name, address):
        self.client.force_authenticate(actor)
        response = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(name=name, address=address),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        from core.models import Opportunity

        return Opportunity.objects.get(pk=response.data["id"])

    def _task_payload(self, **overrides):
        payload = {
            "opportunity": str(self.opportunity_a.pk),
            "stage_record": str(
                self.opportunity_a.stages.get(sequence=2).pk
            ),
            "title": "Review acquisition assumptions",
            "description": "Confirm the underwriting inputs.",
            "status": Task.Status.OPEN,
            "priority": Task.Priority.HIGH,
            "assignee": str(self.team_membership_a.pk),
            "due_at": "2030-01-15T20:00:00Z",
        }
        payload.update(overrides)
        return payload

    def _create_task(self, actor=None, **overrides):
        self.client.force_authenticate(actor or self.owner_a)
        response = self.client.post(
            reverse("task-list"),
            self._task_payload(**overrides),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response

    def test_owner_and_team_create_and_update_tasks_with_utc_and_local_due_dates(self):
        created = self._create_task()
        self.assertEqual(created.data["assignee"], str(self.team_membership_a.pk))
        self.assertEqual(created.data["assignee_email"], self.team_a.email)
        self.assertEqual(created.data["due_at"], "2030-01-15T20:00:00Z")
        self.assertEqual(
            created.data["due_at_local"],
            "2030-01-15T12:00:00-08:00",
        )
        self.assertEqual(
            created.data["workspace_timezone"],
            "America/Los_Angeles",
        )
        self.assertFalse(created.data["is_overdue"])

        task_id = created.data["id"]
        self.client.force_authenticate(self.team_a)
        updated = self.client.patch(
            reverse("task-detail", args=[task_id]),
            {
                "status": Task.Status.COMPLETED,
                "priority": Task.Priority.URGENT,
            },
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK, updated.data)
        self.assertEqual(updated.data["status"], Task.Status.COMPLETED)
        self.assertEqual(updated.data["priority"], Task.Priority.URGENT)
        self.assertIsNotNone(updated.data["completed_at"])
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                object_id=str(task_id),
                event_type="task.completed",
            ).exists()
        )

    def test_due_dates_require_an_explicit_offset_and_overdue_filters_match_state(self):
        missing_offset = self.client.post(
            reverse("task-list"),
            self._task_payload(due_at="2030-01-15T20:00:00"),
            format="json",
        )
        self.assertEqual(missing_offset.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("due_at", missing_offset.data)

        overdue_due_at = (timezone.now() - timedelta(hours=2)).isoformat()
        overdue = self._create_task(
            title="Overdue task",
            due_at=overdue_due_at,
        )
        self.assertTrue(overdue.data["is_overdue"])

        upcoming = self._create_task(title="Upcoming task")
        overdue_listing = self.client.get(
            reverse("task-list"),
            {"overdue": "true"},
        )
        self.assertEqual(overdue_listing.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in overdue_listing.data],
            [overdue.data["id"]],
        )
        upcoming_listing = self.client.get(
            reverse("task-list"),
            {"due": "upcoming"},
        )
        self.assertEqual(upcoming_listing.status_code, status.HTTP_200_OK)
        self.assertIn(
            upcoming.data["id"],
            [item["id"] for item in upcoming_listing.data],
        )

    def test_viewer_is_read_only_and_task_deletion_is_explicitly_blocked(self):
        created = self._create_task()
        task_id = created.data["id"]

        self.client.force_authenticate(self.viewer_a)
        listing = self.client.get(reverse("task-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data[0]["allowed_actions"], [])
        blocked_create = self.client.post(
            reverse("task-list"),
            self._task_payload(title="Viewer task"),
            format="json",
        )
        blocked_update = self.client.patch(
            reverse("task-detail", args=[task_id]),
            {"title": "Viewer edit"},
            format="json",
        )
        self.assertEqual(blocked_create.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(blocked_update.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.owner_a)
        blocked_delete = self.client.delete(
            reverse("task-detail", args=[task_id]),
        )
        self.assertEqual(
            blocked_delete.status_code,
            status.HTTP_409_CONFLICT,
            blocked_delete.data,
        )
        self.assertTrue(Task.objects.filter(pk=task_id).exists())
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                object_id=str(task_id),
                event_type="task.delete_blocked",
            ).exists()
        )
        self.assertGreaterEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="task.access_blocked",
            ).count(),
            2,
        )

    def test_cross_workspace_task_targets_and_assignments_are_opaque_and_audited(self):
        cases = [
            self._task_payload(
                opportunity=str(self.opportunity_b.pk),
                stage_record=None,
            ),
            self._task_payload(assignee=str(self.owner_membership_b.pk)),
            self._task_payload(
                stage_record=str(
                    self.opportunity_b.stages.get(sequence=2).pk
                )
            ),
        ]
        for payload in cases:
            response = self.client.post(
                reverse("task-list"),
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(Task.objects.filter(organization=self.organization_a).exists())
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="task.access_blocked",
            ).count(),
            3,
        )
        self.assertFalse(
            AuditEvent.objects.filter(
                organization=self.organization_b,
                event_type="task.access_blocked",
            ).exists()
        )

    def test_membership_active_indicator_and_inactive_assignment_rejection(self):
        self.team_a.is_active = False
        self.team_a.save(update_fields=["is_active"])
        memberships = self.client.get(reverse("membership-list"))
        self.assertEqual(memberships.status_code, status.HTTP_200_OK)
        team_payload = next(
            item
            for item in memberships.data
            if item["id"] == str(self.team_membership_a.pk)
        )
        self.assertFalse(team_payload["is_active"])

        rejected = self.client.post(
            reverse("task-list"),
            self._task_payload(),
            format="json",
        )
        self.assertEqual(rejected.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(Task.objects.filter(organization=self.organization_a).exists())
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="task.access_blocked",
                metadata__reason="invalid_assignee",
            ).exists()
        )

    def test_comments_are_plain_text_author_edited_and_prior_value_is_audited(self):
        created = self.client.post(
            reverse("comment-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "body": "<script>alert('x')</script>Review <b>title</b>.",
            },
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertNotIn("<", created.data["body"])
        self.assertFalse(created.data["is_edited"])
        original_body = created.data["body"]

        edited = self.client.patch(
            reverse("comment-detail", args=[created.data["id"]]),
            {"body": "Reviewed and approved for the next discussion."},
            format="json",
        )
        self.assertEqual(edited.status_code, status.HTTP_200_OK, edited.data)
        self.assertTrue(edited.data["is_edited"])
        self.assertIsNotNone(edited.data["edited_at"])
        audit = AuditEvent.objects.get(
            organization=self.organization_a,
            event_type="comment.edited",
            object_id=str(created.data["id"]),
        )
        self.assertEqual(audit.metadata["previous_body"], original_body)

        self.client.force_authenticate(self.team_a)
        not_author = self.client.patch(
            reverse("comment-detail", args=[created.data["id"]]),
            {"body": "A different member cannot rewrite this."},
            format="json",
        )
        self.assertEqual(not_author.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.owner_a)
        blocked_delete = self.client.delete(
            reverse("comment-detail", args=[created.data["id"]]),
        )
        self.assertEqual(blocked_delete.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(Comment.objects.filter(pk=created.data["id"]).exists())

    def test_comment_targets_roles_and_workspace_isolation(self):
        task = self._create_task().data
        self.client.force_authenticate(self.team_a)
        task_comment = self.client.post(
            reverse("comment-list"),
            {
                "task": task["id"],
                "body": "The assigned task is underway.",
            },
            format="json",
        )
        self.assertEqual(
            task_comment.status_code,
            status.HTTP_201_CREATED,
            task_comment.data,
        )
        self.assertEqual(str(task_comment.data["task"]), task["id"])
        self.assertEqual(
            task_comment.data["target_opportunity"],
            str(self.opportunity_a.pk),
        )

        self.client.force_authenticate(self.viewer_a)
        listing = self.client.get(
            reverse("comment-list"),
            {"task": task["id"]},
        )
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        blocked = self.client.post(
            reverse("comment-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "body": "Viewer comment",
            },
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.owner_a)
        foreign = self.client.post(
            reverse("comment-list"),
            {
                "opportunity": str(self.opportunity_b.pk),
                "body": "Foreign comment",
            },
            format="json",
        )
        self.assertEqual(foreign.status_code, status.HTTP_404_NOT_FOUND)
        detail = self.client.get(
            reverse("comment-detail", args=[task_comment.data["id"]]),
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(self.owner_b)
        hidden = self.client.get(
            reverse("comment-detail", args=[task_comment.data["id"]]),
        )
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_b,
                event_type="comment.access_blocked",
            ).exists()
        )

    def test_notifications_are_recipient_scoped_deduplicated_and_marked_read(self):
        owner_notification, created = create_notification(
            organization=self.organization_a,
            recipient=self.owner_a,
            notification_type=Notification.Type.APPROVAL_REQUEST,
            title="Approval requested",
            message="A workflow stage is ready for review.",
            dedupe_key="approval-request:test:1",
            related_resource_type="opportunity",
            related_resource_id=str(self.opportunity_a.pk),
            actor=self.team_a,
            enqueue_email=False,
        )
        duplicate, duplicate_created = create_notification(
            organization=self.organization_a,
            recipient=self.owner_a,
            notification_type=Notification.Type.APPROVAL_REQUEST,
            title="Approval requested",
            message="A workflow stage is ready for review.",
            dedupe_key="approval-request:test:1",
            related_resource_type="opportunity",
            related_resource_id=str(self.opportunity_a.pk),
            actor=self.team_a,
            enqueue_email=False,
        )
        team_notification, _created = create_notification(
            organization=self.organization_a,
            recipient=self.team_a,
            notification_type=Notification.Type.TASK_ASSIGNMENT,
            title="Task assigned",
            message="A task was assigned to you.",
            dedupe_key="task-assignment:test:1",
            related_resource_type="task",
            related_resource_id="test-task",
            actor=self.owner_a,
            enqueue_email=False,
        )
        self.assertTrue(created)
        self.assertFalse(duplicate_created)
        self.assertEqual(owner_notification.pk, duplicate.pk)

        listing = self.client.get(reverse("notification-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in listing.data],
            [str(owner_notification.pk)],
        )
        count = self.client.get(reverse("notification-unread-count"))
        self.assertEqual(count.data, {"count": 1})
        marked = self.client.post(
            reverse("notification-read", args=[owner_notification.pk]),
            {},
            format="json",
        )
        self.assertEqual(marked.status_code, status.HTTP_200_OK, marked.data)
        self.assertTrue(marked.data["is_read"])
        self.assertEqual(marked.data["allowed_actions"], [])

        hidden = self.client.get(
            reverse("notification-detail", args=[team_notification.pk]),
        )
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(
            AuditEvent.objects.filter(
                organization=self.organization_a,
                event_type="notification.access_blocked",
                object_id=str(team_notification.pk),
            ).exists()
        )

    def test_viewer_can_mark_only_own_notifications_read_and_records_survive_logout(self):
        viewer_notification, _created = create_notification(
            organization=self.organization_a,
            recipient=self.viewer_a,
            notification_type=Notification.Type.DOCUMENT_SCAN_RESULT,
            title="Document scan complete",
            message="A document is ready.",
            dedupe_key="document-scan:test:viewer",
            related_resource_type="document",
            related_resource_id="test-document",
            enqueue_email=False,
        )
        task = self._create_task().data
        comment = self.client.post(
            reverse("comment-list"),
            {
                "opportunity": str(self.opportunity_a.pk),
                "body": "This persists across sessions.",
            },
            format="json",
        ).data

        refreshed_client = APIClient()
        refreshed_client.force_authenticate(self.viewer_a)
        marked = refreshed_client.post(
            reverse("notification-read", args=[viewer_notification.pk]),
            {},
            format="json",
        )
        self.assertEqual(marked.status_code, status.HTTP_200_OK, marked.data)
        task_detail = refreshed_client.get(
            reverse("task-detail", args=[task["id"]]),
        )
        comment_detail = refreshed_client.get(
            reverse("comment-detail", args=[comment["id"]]),
        )
        self.assertEqual(task_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(comment_detail.status_code, status.HTTP_200_OK)

        refreshed_client.force_authenticate(user=None)
        self.assertEqual(
            refreshed_client.get(reverse("task-list")).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertTrue(Task.objects.filter(pk=task["id"]).exists())
        self.assertTrue(Comment.objects.filter(pk=comment["id"]).exists())

    def test_public_jobs_cannot_target_internal_notification_resources(self):
        foreign_notification, _ = create_notification(
            organization=self.organization_b,
            recipient=self.owner_b,
            notification_type=Notification.Type.TASK_DUE,
            title="Foreign task due",
            message="A foreign task is due.",
            dedupe_key="foreign-notification-job-target",
            related_resource_type="task",
            related_resource_id="foreign-task",
            enqueue_email=False,
        )
        responses = []
        for suffix, resource_id in [
            ("foreign", str(foreign_notification.pk)),
            ("missing", str(uuid.uuid4())),
        ]:
            response = self.client.post(
                reverse("job-list"),
                {
                    "job_type": Job.Type.TRANSACTIONAL_EMAIL,
                    "idempotency_key": f"public-notification-{suffix}",
                    "related_resource_type": "notification",
                    "related_resource_id": resource_id,
                },
                format="json",
            )
            self.assertEqual(
                response.status_code,
                status.HTTP_400_BAD_REQUEST,
                response.data,
            )
            responses.append(response.data)

        self.assertEqual(responses[0], responses[1])
        self.assertIn("related_resource_type", responses[0])
        self.assertFalse(
            Job.objects.filter(
                organization=self.organization_a,
                idempotency_key__startswith="public-notification-",
            ).exists()
        )
