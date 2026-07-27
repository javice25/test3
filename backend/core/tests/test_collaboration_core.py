import uuid
from datetime import datetime, timedelta, timezone as datetime_timezone
from types import SimpleNamespace

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from core.collaboration_services import (
    CollaborationConflict,
    create_comment,
    create_notification,
    create_task,
    edit_comment,
    execute_notification_email_job,
    process_due_task_reminders,
    reject_comment_deletion,
    reject_task_deletion,
    schedule_ai_result_notification,
    schedule_approval_request_notification,
    schedule_approval_result_notification,
    schedule_document_scan_notification,
    set_notification_read_state,
    update_task,
)
from core.job_services import NonRetryableJobError, create_job
from core.models import (
    AuditEvent,
    Comment,
    Job,
    Membership,
    Notification,
    Opportunity,
    Organization,
    Task,
)
from core.notifications.email import (
    EmailDeliveryResult,
    NotificationEmailAdapter,
)
from core.tasks import execute_job, process_task_reminders

from .helpers import verified_user, workspace_for


class DeliveredEmailAdapter(NotificationEmailAdapter):
    def send_notification(self, notification):
        return EmailDeliveryResult(
            provider="test-delivery",
            status="delivered",
            reference=f"delivered-{notification.pk}",
        )


@override_settings(NOTIFICATION_EMAIL_ENABLED=False)
class CollaborationCoreTests(TestCase):
    def setUp(self):
        self.owner = verified_user("collaboration-core-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Collaboration Core Workspace",
        )
        self.owner_membership = self.owner.membership
        self.team = verified_user("collaboration-core-team@example.com")
        self.team_membership = Membership.objects.create(
            organization=self.organization,
            user=self.team,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("collaboration-core-viewer@example.com")
        self.viewer_membership = Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.opportunity = Opportunity.objects.create(
            organization=self.organization,
            name="Collaboration Opportunity",
            created_by=self.owner,
        )

        self.other_owner = verified_user(
            "collaboration-core-other@example.com"
        )
        self.other_organization = workspace_for(
            self.other_owner,
            "Other Collaboration Workspace",
        )
        self.other_membership = self.other_owner.membership

    def create_default_task(self, **overrides):
        values = {
            "organization": self.organization,
            "opportunity": self.opportunity,
            "actor": self.owner,
            "title": "Review project assumptions",
            "description": "Confirm the current inputs.",
            "assignee": self.team_membership,
            "priority": Task.Priority.HIGH,
        }
        values.update(overrides)
        return create_task(**values)

    def test_task_permissions_assignment_completion_and_delete_restriction(self):
        task = self.create_default_task()
        self.assertEqual(task.assignment_version, 1)
        self.assertEqual(task.assignee, self.team_membership)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.team,
                notification_type=Notification.Type.TASK_ASSIGNMENT,
            ).exists()
        )

        completed = update_task(
            task=task,
            actor=self.team,
            changes={
                "status": Task.Status.COMPLETED,
                "priority": Task.Priority.URGENT,
            },
        )
        self.assertEqual(completed.status, Task.Status.COMPLETED)
        self.assertIsNotNone(completed.completed_at)
        self.assertTrue(
            AuditEvent.objects.filter(
                object_id=str(task.pk),
                event_type="task.completed",
            ).exists()
        )

        with self.assertRaises(PermissionDenied):
            create_task(
                organization=self.organization,
                opportunity=self.opportunity,
                actor=self.viewer,
                title="Viewer cannot create",
            )
        with self.assertRaises(CollaborationConflict):
            reject_task_deletion(task=task, actor=self.owner)
        with self.assertRaises(ValidationError):
            task.delete()
        with self.assertRaises(ValidationError):
            Task.objects.filter(pk=task.pk).delete()
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())

    def test_cross_workspace_and_inactive_assignments_are_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_default_task(assignee=self.other_membership)

        self.team.is_active = False
        self.team.save(update_fields=["is_active"])
        with self.assertRaises(ValidationError):
            self.create_default_task(assignee=self.team_membership)

        with self.assertRaises(ValidationError):
            Task.objects.create(
                organization=self.organization,
                opportunity=self.opportunity,
                created_by=self.owner,
                title="<script>unsafe</script>",
            )

    def test_task_due_dates_are_utc_aware_and_due_changes_version_reminders(self):
        self.organization.timezone_name = "America/Los_Angeles"
        self.organization.save(update_fields=["timezone_name", "updated_at"])
        due_at = datetime(
            2030,
            1,
            15,
            20,
            0,
            tzinfo=datetime_timezone.utc,
        )
        task = self.create_default_task(due_at=due_at)
        self.assertEqual(task.due_version, 1)
        self.assertEqual(task.due_at.utcoffset(), timedelta(0))
        self.assertEqual(self.organization.timezone_name, "America/Los_Angeles")

        revised_due = due_at + timedelta(days=1)
        task = update_task(
            task=task,
            actor=self.owner,
            changes={"due_at": revised_due},
        )
        self.assertEqual(task.due_version, 2)
        with self.assertRaises(ValidationError):
            update_task(
                task=task,
                actor=self.owner,
                changes={"due_at": datetime(2030, 1, 20, 12, 0)},
            )
        with self.assertRaises(ValidationError):
            Organization.objects.create(
                name="Invalid Time Zone",
                timezone_name="Not/A_Time_Zone",
            )

    def test_comment_script_sanitization_and_edit_history(self):
        comment = create_comment(
            organization=self.organization,
            opportunity=self.opportunity,
            actor=self.owner,
            body="<script>alert(1)</script><b>Hello</b>",
        )
        self.assertEqual(comment.body, "Hello")
        self.assertNotIn("<", comment.body)
        self.assertNotIn("script", comment.body.lower())

        edited = edit_comment(
            comment=comment,
            actor=self.owner,
            body="<i>Updated</i>\x00 safely",
        )
        self.assertEqual(edited.body, "Updated safely")
        self.assertTrue(edited.is_edited)
        event = AuditEvent.objects.get(
            object_id=str(comment.pk),
            event_type="comment.edited",
        )
        self.assertEqual(event.metadata["previous_body"], "Hello")
        self.assertEqual(event.metadata["new_body"], "Updated safely")

        with self.assertRaises(PermissionDenied):
            edit_comment(
                comment=comment,
                actor=self.team,
                body="Not the author",
            )
        with self.assertRaises(PermissionDenied):
            create_comment(
                organization=self.organization,
                opportunity=self.opportunity,
                actor=self.viewer,
                body="Viewer cannot comment",
            )
        with self.assertRaises(CollaborationConflict):
            reject_comment_deletion(comment=comment, actor=self.owner)
        with self.assertRaises(ValidationError):
            Comment.objects.filter(pk=comment.pk).delete()

    def test_comment_mentions_active_workspace_member_once(self):
        comment = create_comment(
            organization=self.organization,
            opportunity=self.opportunity,
            actor=self.owner,
            body=f"Please review @{self.team.email}.",
        )
        notifications = Notification.objects.filter(
            recipient=self.team,
            notification_type=Notification.Type.COMMENT_MENTION,
            related_resource_id=str(comment.pk),
        )
        self.assertEqual(notifications.count(), 1)
        edit_comment(
            comment=comment,
            actor=self.owner,
            body=f"Reminder for @{self.team.email}.",
        )
        self.assertEqual(notifications.count(), 1)

    def test_notifications_are_deduplicated_recipient_scoped_and_audited(self):
        notification, created = create_notification(
            organization=self.organization,
            recipient=self.viewer,
            notification_type=Notification.Type.APPROVAL_REQUEST,
            title="Approval requested",
            message="A stage is ready.",
            dedupe_key="approval-request:one",
            related_resource_type="approval",
            related_resource_id="approval-one",
            actor=self.team,
        )
        duplicate, duplicate_created = create_notification(
            organization=self.organization,
            recipient=self.viewer,
            notification_type=Notification.Type.APPROVAL_REQUEST,
            title="Changed text does not duplicate the event",
            message="Changed event text.",
            dedupe_key="approval-request:one",
            related_resource_type="approval",
            related_resource_id="approval-one",
        )
        self.assertTrue(created)
        self.assertFalse(duplicate_created)
        self.assertEqual(notification.pk, duplicate.pk)
        self.assertEqual(
            Notification.objects.filter(
                organization=self.organization,
                recipient=self.viewer,
            ).count(),
            1,
        )

        read = set_notification_read_state(
            notification=notification,
            actor=self.viewer,
        )
        self.assertTrue(read.is_read)
        self.assertTrue(
            AuditEvent.objects.filter(
                object_id=str(notification.pk),
                event_type="notification.read",
            ).exists()
        )
        with self.assertRaises(PermissionDenied):
            set_notification_read_state(
                notification=notification,
                actor=self.owner,
            )

    def test_internal_notification_email_jobs_cannot_be_forged_or_probed(self):
        foreign_notification, _ = create_notification(
            organization=self.other_organization,
            recipient=self.other_owner,
            notification_type=Notification.Type.TASK_DUE,
            title="Foreign task due",
            message="A foreign task is due.",
            dedupe_key="foreign-task-due",
            related_resource_type="task",
            related_resource_id="foreign-task",
            enqueue_email=False,
        )
        with self.assertRaises(ValidationError):
            create_job(
                organization=self.organization,
                actor=self.owner,
                job_type=Job.Type.TRANSACTIONAL_EMAIL,
                idempotency_key="forged-notification-job",
                related_resource_type="notification",
                related_resource_id=str(foreign_notification.pk),
                enqueue=False,
            )

        errors = []
        for suffix, resource_id in [
            ("foreign", str(foreign_notification.pk)),
            ("missing", "00000000-0000-0000-0000-000000000000"),
        ]:
            job = Job.objects.create(
                organization=self.organization,
                job_type=Job.Type.TRANSACTIONAL_EMAIL,
                status=Job.Status.RUNNING,
                created_by=self.owner,
                idempotency_key=f"direct-forged-{suffix}",
                request_fingerprint="0" * 64,
                related_resource_type="notification",
                related_resource_id=resource_id,
            )
            with self.assertRaises(NonRetryableJobError) as raised:
                execute_notification_email_job(job)
            errors.append((raised.exception.code, raised.exception.safe_message))

        self.assertEqual(
            errors,
            [
                (
                    "invalid_notification_email_job",
                    "The notification email job is invalid.",
                ),
                (
                    "invalid_notification_email_job",
                    "The notification email job is invalid.",
                ),
            ],
        )

    def test_reminder_buckets_are_idempotent_and_skip_terminal_tasks(self):
        now = datetime(
            2030,
            1,
            10,
            12,
            0,
            tzinfo=datetime_timezone.utc,
        )
        due_soon = self.create_default_task(
            title="Due soon",
            due_at=now + timedelta(hours=12),
        )
        due_now = self.create_default_task(
            title="Due now",
            due_at=now - timedelta(hours=2),
        )
        overdue_one = self.create_default_task(
            title="One day overdue",
            due_at=now - timedelta(days=1, hours=2),
        )
        overdue_three = self.create_default_task(
            title="Three days overdue",
            due_at=now - timedelta(days=3, hours=2),
        )
        too_old = self.create_default_task(
            title="Too old",
            due_at=now - timedelta(days=4),
        )
        completed = self.create_default_task(
            title="Completed",
            due_at=now - timedelta(hours=1),
            status=Task.Status.COMPLETED,
        )
        cancelled = self.create_default_task(
            title="Cancelled",
            due_at=now - timedelta(hours=1),
            status=Task.Status.CANCELLED,
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                object_id=str(completed.pk),
                event_type="task.completed",
            ).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                object_id=str(cancelled.pk),
                event_type="task.cancelled",
            ).exists()
        )

        first = process_due_task_reminders(now=now)
        second = process_due_task_reminders(now=now)
        self.assertEqual(first["total_created"], 4)
        self.assertEqual(second["total_created"], 0)
        self.assertTrue(
            Notification.objects.filter(
                related_resource_id=str(due_soon.pk),
                notification_type=Notification.Type.TASK_DUE_SOON,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                related_resource_id=str(due_now.pk),
                notification_type=Notification.Type.TASK_DUE,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                related_resource_id=str(overdue_one.pk),
                notification_type=Notification.Type.TASK_OVERDUE,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                related_resource_id=str(overdue_three.pk),
                notification_type=Notification.Type.TASK_OVERDUE,
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                related_resource_id__in=[
                    str(too_old.pk),
                    str(completed.pk),
                    str(cancelled.pk),
                ],
                notification_type__in=[
                    Notification.Type.TASK_DUE,
                    Notification.Type.TASK_OVERDUE,
                ],
            ).exists()
        )

    def test_celery_reminder_task_is_browser_independent(self):
        due_at = timezone.now() + timedelta(hours=12)
        task = self.create_default_task(due_at=due_at)
        result = process_task_reminders.apply(throw=False)
        self.assertTrue(result.successful(), result.result)
        self.assertTrue(
            Notification.objects.filter(
                related_resource_id=str(task.pk),
                notification_type=Notification.Type.TASK_DUE_SOON,
            ).exists()
        )

    def test_approval_request_and_result_notifications_are_deduplicated(self):
        second_owner = verified_user("second-approval-owner@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=second_owner,
            role=Membership.Role.OWNER,
        )
        approval = SimpleNamespace(
            pk=uuid.uuid4(),
            organization=self.organization,
            requested_by=self.team,
            decided_by=self.owner,
            stage_record=SimpleNamespace(name="Acquire Land"),
            status="approved",
        )
        with self.captureOnCommitCallbacks(execute=True):
            schedule_approval_request_notification(approval)
            schedule_approval_request_notification(approval)
        request_notifications = Notification.objects.filter(
            notification_type=Notification.Type.APPROVAL_REQUEST,
            related_resource_id=str(approval.pk),
        )
        self.assertEqual(request_notifications.count(), 2)
        self.assertSetEqual(
            set(request_notifications.values_list("recipient_id", flat=True)),
            {self.owner.pk, second_owner.pk},
        )

        with self.captureOnCommitCallbacks(execute=True):
            schedule_approval_result_notification(approval)
            schedule_approval_result_notification(approval)
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.team,
                notification_type=Notification.Type.APPROVAL_RESULT,
                related_resource_id=str(approval.pk),
            ).count(),
            1,
        )

    def test_ai_completion_and_failure_notifications_are_deduplicated(self):
        for status_value, expected_type in [
            ("completed", Notification.Type.AI_COMPLETION),
            ("failed", Notification.Type.AI_FAILURE),
        ]:
            analysis = SimpleNamespace(
                pk=uuid.uuid4(),
                organization=self.organization,
                created_by=self.team,
                status=status_value,
                version=1,
            )
            with self.captureOnCommitCallbacks(execute=True):
                schedule_ai_result_notification(analysis)
                schedule_ai_result_notification(analysis)
            self.assertEqual(
                Notification.objects.filter(
                    recipient=self.team,
                    notification_type=expected_type,
                    related_resource_id=str(analysis.pk),
                ).count(),
                1,
            )

    def test_all_terminal_document_scan_results_notify_once(self):
        labels = {
            "clean": "Clean",
            "infected": "Infected",
            "failed": "Failed",
        }
        for scan_status in labels:
            document = SimpleNamespace(
                pk=uuid.uuid4(),
                organization=self.organization,
                created_by=self.team,
                scan_status=scan_status,
                original_filename=f"{scan_status}.pdf",
                get_scan_status_display=lambda value=scan_status: labels[value],
            )
            with self.captureOnCommitCallbacks(execute=True):
                schedule_document_scan_notification(document)
                schedule_document_scan_notification(document)
            self.assertEqual(
                Notification.objects.filter(
                    recipient=self.team,
                    notification_type=Notification.Type.DOCUMENT_SCAN_RESULT,
                    related_resource_id=str(document.pk),
                ).count(),
                1,
            )


@override_settings(
    NOTIFICATION_EMAIL_ENABLED=True,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=False,
)
class NotificationEmailJobTests(TestCase):
    def setUp(self):
        self.owner = verified_user("notification-email-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Notification Email Workspace",
        )

    def create_queued_notification(self, key):
        notification, created = create_notification(
            organization=self.organization,
            recipient=self.owner,
            notification_type=Notification.Type.TASK_DUE,
            title="Task due",
            message="A task is due.",
            dedupe_key=key,
            related_resource_type="task",
            related_resource_id=key,
        )
        self.assertTrue(created)
        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.QUEUED,
        )
        self.assertIsNotNone(notification.email_job_id)
        return notification

    def test_deterministic_fake_email_job_is_persisted_and_simulated(self):
        notification = self.create_queued_notification("fake-email")
        result = execute_job.apply(
            args=[str(notification.email_job_id)],
            throw=False,
        )
        self.assertTrue(result.successful(), result.result)
        notification.refresh_from_db()
        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.SIMULATED,
        )
        self.assertIsNotNone(notification.email_attempted_at)
        job = Job.objects.get(pk=notification.email_job_id)
        self.assertEqual(job.status, Job.Status.COMPLETED)
        self.assertTrue(
            AuditEvent.objects.filter(
                object_id=str(notification.pk),
                event_type="notification.email_simulated",
            ).exists()
        )

    @override_settings(
        NOTIFICATION_EMAIL_ADAPTER_CLASS=(
            "core.tests.test_collaboration_core.DeliveredEmailAdapter"
        )
    )
    def test_provider_neutral_delivered_state_is_supported(self):
        notification = self.create_queued_notification("delivered-email")
        result = execute_job.apply(
            args=[str(notification.email_job_id)],
            throw=False,
        )
        self.assertTrue(result.successful(), result.result)
        notification.refresh_from_db()
        self.assertEqual(
            notification.email_status,
            Notification.EmailStatus.DELIVERED,
        )

    def test_email_worker_rejects_inactive_or_removed_recipients(self):
        inactive_notification = self.create_queued_notification(
            "inactive-recipient"
        )
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        with self.assertRaises(NonRetryableJobError) as inactive_error:
            execute_notification_email_job(inactive_notification.email_job)
        self.assertEqual(
            inactive_error.exception.code,
            "invalid_notification_email_job",
        )

        team = verified_user("removed-notification-member@example.com")
        membership = Membership.objects.create(
            organization=self.organization,
            user=team,
            role=Membership.Role.TEAM_MEMBER,
        )
        removed_notification, _ = create_notification(
            organization=self.organization,
            recipient=team,
            notification_type=Notification.Type.TASK_DUE,
            title="Task due",
            message="A task is due.",
            dedupe_key="removed-recipient",
            related_resource_type="task",
            related_resource_id="removed-recipient-task",
        )
        membership.delete()
        with self.assertRaises(NonRetryableJobError) as removed_error:
            execute_notification_email_job(removed_notification.email_job)
        self.assertEqual(
            removed_error.exception.code,
            "invalid_notification_email_job",
        )
