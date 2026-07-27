import re
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.module_loading import import_string

from .job_services import (
    NonRetryableJobError,
    RetryableJobError,
    create_system_transactional_email_job,
    enqueue_job,
    normalize_error_code,
    normalize_error_message,
    update_job_progress,
)
from .models import (
    AIAnalysis,
    Approval,
    Comment,
    Document,
    Membership,
    Notification,
    Task,
)
from .notifications.email import (
    EmailAdapterError,
    EmailDeliveryResult,
    NotificationEmailAdapter,
    RetryableEmailAdapterError,
)
from .services import record_audit


COLLABORATION_MUTATOR_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.TEAM_MEMBER,
}
TERMINAL_TASK_STATUSES = {
    Task.Status.COMPLETED,
    Task.Status.CANCELLED,
}
EDITABLE_TASK_FIELDS = {
    "title",
    "description",
    "status",
    "priority",
    "assignee",
    "due_at",
    "stage_record",
}
CONTROL_CHARACTER_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
EXECUTABLE_BLOCK_RE = re.compile(
    r"<\s*(script|style|iframe|object|embed|svg|math)\b[^>]*>"
    r".*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
MENTION_RE = re.compile(
    r"(?<![\w@])@([A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,})",
    re.IGNORECASE,
)


class CollaborationConflict(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _membership_for(*, organization, actor):
    if not actor or not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied("Authentication is required.")
    try:
        return Membership.objects.select_related("user").get(
            organization=organization,
            user=actor,
        )
    except Membership.DoesNotExist as exc:
        raise PermissionDenied(
            "You do not have access to this workspace."
        ) from exc


def ensure_collaboration_reader(*, organization, actor):
    return _membership_for(organization=organization, actor=actor)


def ensure_collaboration_mutator(*, organization, actor):
    membership = _membership_for(organization=organization, actor=actor)
    if membership.role not in COLLABORATION_MUTATOR_ROLES:
        raise PermissionDenied(
            "Your workspace role cannot change tasks or comments."
        )
    return membership


def _plain_text(
    value,
    *,
    field,
    max_length,
    required,
    single_line=False,
):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValidationError({field: "Enter plain text."})
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    normalized = EXECUTABLE_BLOCK_RE.sub("", normalized)
    normalized = strip_tags(normalized)
    normalized = CONTROL_CHARACTER_RE.sub("", normalized)
    if single_line:
        normalized = " ".join(normalized.split())
    else:
        normalized = normalized.strip()
    if required and not normalized:
        raise ValidationError({field: "This field is required."})
    if len(normalized) > max_length:
        raise ValidationError(
            {field: f"This field cannot exceed {max_length:,} characters."}
        )
    return normalized


def _validate_task_target(*, organization, opportunity, stage_record):
    if opportunity.organization_id != organization.pk:
        raise PermissionDenied(
            "The opportunity does not belong to this workspace."
        )
    if stage_record and stage_record.opportunity_id != opportunity.pk:
        raise ValidationError(
            {"stage_record": "The stage does not belong to this opportunity."}
        )


def _validate_assignee(*, organization, assignee):
    if assignee is None:
        return
    if (
        not isinstance(assignee, Membership)
        or assignee.organization_id != organization.pk
        or not assignee.user.is_active
    ):
        raise ValidationError(
            {"assignee": "Assignee must be an active workspace member."}
        )


def _task_notification(
    *,
    task,
    recipient_membership,
    notification_type,
    title,
    message,
    dedupe_key,
):
    if not recipient_membership or not recipient_membership.user.is_active:
        return None, False
    return create_notification(
        organization=task.organization,
        recipient=recipient_membership.user,
        notification_type=notification_type,
        title=title,
        message=message,
        dedupe_key=dedupe_key,
        related_resource_type="task",
        related_resource_id=str(task.pk),
        actor=None,
    )


def _notify_task_assignment(task):
    if not task.assignee_id:
        return None, False
    return _task_notification(
        task=task,
        recipient_membership=task.assignee,
        notification_type=Notification.Type.TASK_ASSIGNMENT,
        title="Task assigned",
        message=f'You were assigned "{task.title}".',
        dedupe_key=(
            f"task-assignment:{task.pk}:"
            f"{task.assignment_version}"
        ),
    )


@transaction.atomic
def create_task(
    *,
    organization,
    opportunity,
    actor,
    title,
    description="",
    status=Task.Status.OPEN,
    priority=Task.Priority.NORMAL,
    assignee=None,
    due_at=None,
    stage_record=None,
):
    ensure_collaboration_mutator(organization=organization, actor=actor)
    _validate_task_target(
        organization=organization,
        opportunity=opportunity,
        stage_record=stage_record,
    )
    _validate_assignee(organization=organization, assignee=assignee)
    if status not in Task.Status.values:
        raise ValidationError({"status": "Select a valid task status."})
    if priority not in Task.Priority.values:
        raise ValidationError({"priority": "Select a valid task priority."})
    now = timezone.now()
    task = Task.objects.create(
        organization=organization,
        opportunity=opportunity,
        stage_record=stage_record,
        title=_plain_text(
            title,
            field="title",
            max_length=200,
            required=True,
            single_line=True,
        ),
        description=_plain_text(
            description,
            field="description",
            max_length=5000,
            required=False,
        ),
        status=status,
        priority=priority,
        created_by=actor,
        assignee=assignee,
        due_at=due_at,
        completed_at=now if status == Task.Status.COMPLETED else None,
        assignment_version=1 if assignee else 0,
        due_version=1 if due_at else 0,
    )
    record_audit(
        organization=organization,
        actor=actor,
        event_type="task.created",
        target=task,
        description="Task created.",
        metadata={
            "opportunity_id": str(opportunity.pk),
            "stage_record_id": (
                str(stage_record.pk) if stage_record else None
            ),
            "status": task.status,
            "priority": task.priority,
            "assignee_membership_id": (
                str(assignee.pk) if assignee else None
            ),
            "due_at": task.due_at.isoformat() if task.due_at else None,
        },
    )
    if task.status == Task.Status.COMPLETED:
        record_audit(
            organization=organization,
            actor=actor,
            event_type="task.completed",
            target=task,
            description="Task completed.",
            metadata={"completed_at": task.completed_at.isoformat()},
        )
    elif task.status == Task.Status.CANCELLED:
        record_audit(
            organization=organization,
            actor=actor,
            event_type="task.cancelled",
            target=task,
            description="Task cancelled.",
            metadata={},
        )
    if assignee:
        record_audit(
            organization=organization,
            actor=actor,
            event_type="task.assigned",
            target=task,
            description="Task assigned.",
            metadata={
                "assignee_membership_id": str(assignee.pk),
                "assignee_user_id": str(assignee.user_id),
                "assignment_version": task.assignment_version,
            },
        )
        _notify_task_assignment(task)
    return task


def _serialized_task_value(field, value):
    if field == "assignee":
        return str(value.pk) if value else None
    if field == "stage_record":
        return str(value.pk) if value else None
    if field == "due_at":
        return value.isoformat() if value else None
    return value


@transaction.atomic
def update_task(*, task, actor, changes):
    if not isinstance(changes, dict):
        raise ValidationError("Task changes must be an object.")
    unknown_fields = set(changes) - EDITABLE_TASK_FIELDS
    if unknown_fields:
        raise ValidationError(
            {
                "fields": (
                    "Unsupported task fields: "
                    + ", ".join(sorted(unknown_fields))
                )
            }
        )
    locked = (
        Task.objects.select_for_update()
        .select_related(
            "organization",
            "opportunity",
            "stage_record",
            "assignee",
            "assignee__user",
        )
        .get(pk=task.pk)
    )
    ensure_collaboration_mutator(
        organization=locked.organization,
        actor=actor,
    )
    if "title" in changes:
        changes["title"] = _plain_text(
            changes["title"],
            field="title",
            max_length=200,
            required=True,
            single_line=True,
        )
    if "description" in changes:
        changes["description"] = _plain_text(
            changes["description"],
            field="description",
            max_length=5000,
            required=False,
        )
    if "status" in changes and changes["status"] not in Task.Status.values:
        raise ValidationError({"status": "Select a valid task status."})
    if "priority" in changes and changes["priority"] not in Task.Priority.values:
        raise ValidationError({"priority": "Select a valid task priority."})
    if "assignee" in changes:
        _validate_assignee(
            organization=locked.organization,
            assignee=changes["assignee"],
        )
    if "stage_record" in changes:
        _validate_task_target(
            organization=locked.organization,
            opportunity=locked.opportunity,
            stage_record=changes["stage_record"],
        )

    before = {
        field: _serialized_task_value(field, getattr(locked, field))
        for field in changes
    }
    old_assignee = locked.assignee
    old_status = locked.status
    assignee_changed = (
        "assignee" in changes
        and getattr(changes["assignee"], "pk", None) != locked.assignee_id
    )
    due_changed = (
        "due_at" in changes and changes["due_at"] != locked.due_at
    )
    for field, value in changes.items():
        setattr(locked, field, value)
    if assignee_changed:
        locked.assignment_version += 1
    if due_changed:
        locked.due_version += 1
    if locked.status == Task.Status.COMPLETED:
        locked.completed_at = locked.completed_at or timezone.now()
    else:
        locked.completed_at = None

    after = {
        field: _serialized_task_value(field, getattr(locked, field))
        for field in changes
    }
    changed_fields = [
        field for field in changes if before[field] != after[field]
    ]
    if not changed_fields:
        return locked
    locked.save()
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="task.edited",
        target=locked,
        description="Task edited.",
        metadata={
            "changed_fields": changed_fields,
            "before": {field: before[field] for field in changed_fields},
            "after": {field: after[field] for field in changed_fields},
        },
    )
    if assignee_changed:
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="task.assigned",
            target=locked,
            description=(
                "Task assigned." if locked.assignee_id else "Task unassigned."
            ),
            metadata={
                "previous_assignee_membership_id": (
                    str(old_assignee.pk) if old_assignee else None
                ),
                "assignee_membership_id": (
                    str(locked.assignee_id) if locked.assignee_id else None
                ),
                "assignee_user_id": (
                    str(locked.assignee.user_id)
                    if locked.assignee_id
                    else None
                ),
                "assignment_version": locked.assignment_version,
            },
        )
        if locked.assignee_id:
            _notify_task_assignment(locked)
    if (
        old_status != Task.Status.COMPLETED
        and locked.status == Task.Status.COMPLETED
    ):
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="task.completed",
            target=locked,
            description="Task completed.",
            metadata={"completed_at": locked.completed_at.isoformat()},
        )
    if (
        old_status != Task.Status.CANCELLED
        and locked.status == Task.Status.CANCELLED
    ):
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="task.cancelled",
            target=locked,
            description="Task cancelled.",
            metadata={},
        )
    return locked


def reject_task_deletion(*, task, actor):
    ensure_collaboration_mutator(
        organization=task.organization,
        actor=actor,
    )
    record_audit(
        organization=task.organization,
        actor=actor,
        event_type="task.delete_blocked",
        target=task,
        description="Task deletion was blocked.",
        metadata={},
    )
    raise CollaborationConflict(
        "task_deletion_not_allowed",
        "Tasks cannot be deleted through customer controls.",
    )


def _validate_comment_target(*, organization, opportunity, task):
    if bool(opportunity) == bool(task):
        raise ValidationError(
            "Choose exactly one opportunity or task for the comment."
        )
    if opportunity and opportunity.organization_id != organization.pk:
        raise PermissionDenied(
            "The opportunity does not belong to this workspace."
        )
    if task and task.organization_id != organization.pk:
        raise PermissionDenied("The task does not belong to this workspace.")


def _mentioned_memberships(*, organization, body):
    emails = {match.lower() for match in MENTION_RE.findall(body)}
    if not emails:
        return []
    return list(
        Membership.objects.select_related("user").filter(
            organization=organization,
            user__is_active=True,
            user__email__in=emails,
        )
    )


def _create_mention_notifications(comment):
    for membership in _mentioned_memberships(
        organization=comment.organization,
        body=comment.body,
    ):
        if membership.user_id == comment.author_id:
            continue
        target_name = (
            comment.opportunity.name
            if comment.opportunity_id
            else comment.task.title
        )
        create_notification(
            organization=comment.organization,
            recipient=membership.user,
            notification_type=Notification.Type.COMMENT_MENTION,
            title="You were mentioned",
            message=f"You were mentioned in a comment on {target_name}.",
            dedupe_key=f"comment-mention:{comment.pk}",
            related_resource_type="comment",
            related_resource_id=str(comment.pk),
            actor=comment.author,
        )


@transaction.atomic
def create_comment(
    *,
    organization,
    actor,
    body,
    opportunity=None,
    task=None,
):
    ensure_collaboration_mutator(organization=organization, actor=actor)
    _validate_comment_target(
        organization=organization,
        opportunity=opportunity,
        task=task,
    )
    comment = Comment.objects.create(
        organization=organization,
        opportunity=opportunity,
        task=task,
        body=_plain_text(
            body,
            field="body",
            max_length=10000,
            required=True,
        ),
        author=actor,
    )
    record_audit(
        organization=organization,
        actor=actor,
        event_type="comment.created",
        target=comment,
        description="Comment created.",
        metadata={
            "opportunity_id": (
                str(opportunity.pk) if opportunity else None
            ),
            "task_id": str(task.pk) if task else None,
        },
    )
    _create_mention_notifications(comment)
    return comment


@transaction.atomic
def edit_comment(*, comment, actor, body):
    locked = (
        Comment.objects.select_for_update()
        .select_related("organization", "opportunity", "task", "author")
        .get(pk=comment.pk)
    )
    ensure_collaboration_mutator(
        organization=locked.organization,
        actor=actor,
    )
    if locked.author_id != actor.pk:
        raise PermissionDenied("Only the comment author may edit this comment.")
    normalized = _plain_text(
        body,
        field="body",
        max_length=10000,
        required=True,
    )
    if normalized == locked.body:
        return locked
    previous_body = locked.body
    locked.body = normalized
    locked.edited_at = timezone.now()
    locked.save(update_fields=["body", "edited_at", "updated_at"])
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="comment.edited",
        target=locked,
        description="Comment edited.",
        metadata={
            "previous_body": previous_body,
            "new_body": locked.body,
        },
    )
    _create_mention_notifications(locked)
    return locked


def reject_comment_deletion(*, comment, actor):
    ensure_collaboration_mutator(
        organization=comment.organization,
        actor=actor,
    )
    record_audit(
        organization=comment.organization,
        actor=actor,
        event_type="comment.delete_blocked",
        target=comment,
        description="Comment deletion was blocked.",
        metadata={},
    )
    raise CollaborationConflict(
        "comment_deletion_not_allowed",
        "Comments cannot be deleted through customer controls.",
    )


def _notification_recipient_is_active(*, organization, recipient):
    return bool(
        recipient
        and recipient.is_active
        and Membership.objects.filter(
            organization=organization,
            user=recipient,
        ).exists()
    )


@transaction.atomic
def create_notification(
    *,
    organization,
    recipient,
    notification_type,
    title,
    message,
    dedupe_key,
    related_resource_type="",
    related_resource_id="",
    actor=None,
    enqueue_email=True,
):
    if not _notification_recipient_is_active(
        organization=organization,
        recipient=recipient,
    ):
        return None, False
    if notification_type not in Notification.Type.values:
        raise ValidationError(
            {"notification_type": "Select a valid notification type."}
        )
    normalized_title = _plain_text(
        title,
        field="title",
        max_length=200,
        required=True,
        single_line=True,
    )
    normalized_message = _plain_text(
        message,
        field="message",
        max_length=500,
        required=True,
    )
    normalized_key = _plain_text(
        dedupe_key,
        field="dedupe_key",
        max_length=255,
        required=True,
        single_line=True,
    )
    normalized_resource_type = _plain_text(
        related_resource_type,
        field="related_resource_type",
        max_length=100,
        required=False,
        single_line=True,
    )
    normalized_resource_id = _plain_text(
        related_resource_id,
        field="related_resource_id",
        max_length=100,
        required=False,
        single_line=True,
    )
    if bool(normalized_resource_type) != bool(normalized_resource_id):
        raise ValidationError(
            "Notification resource type and ID must be supplied together."
        )
    notification, created = Notification.objects.get_or_create(
        organization=organization,
        recipient=recipient,
        dedupe_key=normalized_key,
        defaults={
            "notification_type": notification_type,
            "title": normalized_title,
            "message": normalized_message,
            "related_resource_type": normalized_resource_type,
            "related_resource_id": normalized_resource_id,
        },
    )
    if not created:
        return notification, False
    record_audit(
        organization=organization,
        actor=actor,
        event_type="notification.created",
        target=notification,
        description="In-app notification created.",
        metadata={
            "notification_type": notification.notification_type,
            "recipient_id": str(recipient.pk),
            "related_resource_type": normalized_resource_type,
            "related_resource_id": normalized_resource_id,
        },
    )
    if enqueue_email and settings.NOTIFICATION_EMAIL_ENABLED:
        try:
            job, _ = create_system_transactional_email_job(
                organization=organization,
                recipient=recipient,
                idempotency_key=f"notification-email:{notification.pk}",
                notification_id=str(notification.pk),
                enqueue=False,
            )
            notification.email_job = job
            notification.email_status = Notification.EmailStatus.QUEUED
            notification.save(
                update_fields=[
                    "email_job",
                    "email_status",
                    "updated_at",
                ]
            )
            enqueue_job(job)
        except Exception:
            notification.email_status = Notification.EmailStatus.FAILED
            notification.email_attempted_at = timezone.now()
            notification.email_safe_error_code = "email_queue_failed"
            notification.email_safe_error_message = (
                "The notification email could not be queued."
            )
            notification.save(
                update_fields=[
                    "email_status",
                    "email_attempted_at",
                    "email_safe_error_code",
                    "email_safe_error_message",
                    "updated_at",
                ]
            )
            record_audit(
                organization=organization,
                actor=None,
                event_type="notification.email_failed",
                target=notification,
                description="Notification email could not be queued.",
                metadata={"error_code": "email_queue_failed"},
            )
    return notification, True


@transaction.atomic
def set_notification_read_state(
    *,
    notification,
    actor,
    is_read=True,
):
    locked = (
        Notification.objects.select_for_update()
        .select_related("organization", "recipient")
        .get(pk=notification.pk)
    )
    ensure_collaboration_reader(
        organization=locked.organization,
        actor=actor,
    )
    if locked.recipient_id != actor.pk:
        raise PermissionDenied(
            "You may only change your own notifications."
        )
    desired_read_at = timezone.now() if is_read else None
    if bool(locked.read_at) == bool(desired_read_at):
        return locked
    locked.read_at = desired_read_at
    locked.save(update_fields=["read_at", "updated_at"])
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type=(
            "notification.read" if is_read else "notification.unread"
        ),
        target=locked,
        description=(
            "Notification marked read."
            if is_read
            else "Notification marked unread."
        ),
        metadata={"read": bool(is_read)},
    )
    return locked


def _active_reminder_recipient(task):
    if task.assignee_id and task.assignee.user.is_active:
        return task.assignee
    try:
        membership = task.created_by.membership
    except Membership.DoesNotExist:
        return None
    if (
        membership.organization_id == task.organization_id
        and membership.user.is_active
    ):
        return membership
    return None


def process_due_task_reminders(*, now=None):
    current_time = now or timezone.now()
    if timezone.is_naive(current_time):
        raise ValidationError("Reminder processing time must include a time zone.")
    tasks = (
        Task.objects.filter(
            due_at__isnull=False,
        )
        .exclude(status__in=TERMINAL_TASK_STATUSES)
        .select_related(
            "organization",
            "assignee",
            "assignee__user",
            "created_by",
        )
        .order_by("due_at")
    )
    created_counts = {
        "task_due_soon": 0,
        "task_due": 0,
        "task_overdue": 0,
    }
    for task in tasks.iterator():
        recipient = _active_reminder_recipient(task)
        if recipient is None:
            continue
        until_due = task.due_at - current_time
        overdue_for = current_time - task.due_at
        notification_type = None
        phase = None
        title = None
        message = None
        if timedelta(0) < until_due <= timedelta(hours=24):
            notification_type = Notification.Type.TASK_DUE_SOON
            phase = "due-soon"
            title = "Task due soon"
            message = f'"{task.title}" is due within 24 hours.'
        elif timedelta(0) <= overdue_for < timedelta(days=1):
            notification_type = Notification.Type.TASK_DUE
            phase = "due"
            title = "Task due"
            message = f'"{task.title}" is due.'
        elif overdue_for >= timedelta(days=1):
            overdue_day = int(overdue_for.total_seconds() // 86400)
            if 1 <= overdue_day <= 3:
                notification_type = Notification.Type.TASK_OVERDUE
                phase = f"overdue-{overdue_day}"
                title = "Task overdue"
                message = (
                    f'"{task.title}" is {overdue_day} '
                    f'day{"s" if overdue_day != 1 else ""} overdue.'
                )
        if notification_type is None:
            continue
        _, created = _task_notification(
            task=task,
            recipient_membership=recipient,
            notification_type=notification_type,
            title=title,
            message=message,
            dedupe_key=(
                f"task-reminder:{task.pk}:{task.due_version}:{phase}"
            ),
        )
        if created:
            created_counts[notification_type] += 1
    return {
        "status": "completed",
        "created": created_counts,
        "total_created": sum(created_counts.values()),
    }


def get_notification_email_adapter():
    try:
        adapter_class = import_string(
            settings.NOTIFICATION_EMAIL_ADAPTER_CLASS
        )
        adapter = adapter_class()
    except Exception as exc:
        raise ImproperlyConfigured(
            "NOTIFICATION_EMAIL_ADAPTER_CLASS could not be loaded."
        ) from exc
    if not isinstance(adapter, NotificationEmailAdapter):
        raise ImproperlyConfigured(
            "NOTIFICATION_EMAIL_ADAPTER_CLASS must implement notification email."
        )
    return adapter


def _notification_for_email_job(job):
    if (
        job.job_type != job.Type.TRANSACTIONAL_EMAIL
        or job.related_resource_type != "notification"
        or not job.related_resource_id
    ):
        raise NonRetryableJobError(
            "invalid_notification_email_job",
            "The notification email job is invalid.",
        )
    try:
        notification = Notification.objects.select_related(
            "organization",
            "recipient",
        ).get(
            pk=job.related_resource_id,
            organization_id=job.organization_id,
            email_job_id=job.pk,
            recipient__is_active=True,
            recipient__membership__organization_id=job.organization_id,
        )
    except (Notification.DoesNotExist, ValueError):
        raise NonRetryableJobError(
            "invalid_notification_email_job",
            "The notification email job is invalid.",
        ) from None
    return notification


def execute_notification_email_job(job):
    notification = _notification_for_email_job(job)
    if notification.email_status in {
        Notification.EmailStatus.SIMULATED,
        Notification.EmailStatus.DELIVERED,
    }:
        update_job_progress(job.pk, 100)
        return notification
    try:
        result = get_notification_email_adapter().send_notification(
            notification
        )
    except RetryableEmailAdapterError as exc:
        raise RetryableJobError(exc.code, exc.safe_message) from None
    except EmailAdapterError as exc:
        raise NonRetryableJobError(exc.code, exc.safe_message) from None
    except Exception:
        raise NonRetryableJobError(
            "notification_email_failed",
            "The notification email could not be processed.",
        ) from None
    if (
        not isinstance(result, EmailDeliveryResult)
        or result.status not in {"simulated", "delivered"}
    ):
        raise NonRetryableJobError(
            "invalid_email_adapter_result",
            "The notification email adapter returned an invalid result.",
        )
    with transaction.atomic():
        locked = Notification.objects.select_for_update().get(
            pk=notification.pk
        )
        locked.email_status = (
            Notification.EmailStatus.SIMULATED
            if result.status == "simulated"
            else Notification.EmailStatus.DELIVERED
        )
        locked.email_attempted_at = timezone.now()
        locked.email_safe_error_code = ""
        locked.email_safe_error_message = ""
        locked.save(
            update_fields=[
                "email_status",
                "email_attempted_at",
                "email_safe_error_code",
                "email_safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=locked.organization,
            actor=None,
            event_type=(
                "notification.email_simulated"
                if result.status == "simulated"
                else "notification.email_delivered"
            ),
            target=locked,
            description=(
                "Notification email simulated."
                if result.status == "simulated"
                else "Notification email delivered."
            ),
            metadata={
                "provider": result.provider[:100],
                "reference": result.reference[:100],
            },
        )
    update_job_progress(job.pk, 95)
    return locked


def sync_notification_email_retry(*, job, code, message):
    try:
        notification = Notification.objects.get(email_job=job)
    except Notification.DoesNotExist:
        return None
    if notification.email_status in {
        Notification.EmailStatus.SIMULATED,
        Notification.EmailStatus.DELIVERED,
    }:
        return notification
    notification.email_status = Notification.EmailStatus.QUEUED
    notification.email_attempted_at = timezone.now()
    notification.email_safe_error_code = normalize_error_code(code)
    notification.email_safe_error_message = normalize_error_message(message)
    notification.save(
        update_fields=[
            "email_status",
            "email_attempted_at",
            "email_safe_error_code",
            "email_safe_error_message",
            "updated_at",
        ]
    )
    return notification


def fail_notification_email_for_job(*, job, code, message):
    try:
        notification = Notification.objects.get(email_job=job)
    except Notification.DoesNotExist:
        return None
    if notification.email_status in {
        Notification.EmailStatus.SIMULATED,
        Notification.EmailStatus.DELIVERED,
    }:
        return notification
    notification.email_status = Notification.EmailStatus.FAILED
    notification.email_attempted_at = timezone.now()
    notification.email_safe_error_code = normalize_error_code(code)
    notification.email_safe_error_message = normalize_error_message(message)
    notification.save(
        update_fields=[
            "email_status",
            "email_attempted_at",
            "email_safe_error_code",
            "email_safe_error_message",
            "updated_at",
        ]
    )
    record_audit(
        organization=notification.organization,
        actor=None,
        event_type="notification.email_failed",
        target=notification,
        description="Notification email failed safely.",
        metadata={"error_code": notification.email_safe_error_code},
    )
    return notification


def cancel_notification_email_for_job(*, job, actor):
    return fail_notification_email_for_job(
        job=job,
        code="notification_email_cancelled",
        message="The notification email was cancelled.",
    )


def _safe_lifecycle_notification(*, target, callback):
    try:
        callback()
    except Exception:
        try:
            record_audit(
                organization=target.organization,
                actor=None,
                event_type="notification.creation_failed",
                target=target,
                description="A lifecycle notification could not be created.",
                metadata={},
            )
        except Exception:
            pass


def schedule_approval_request_notification(approval):
    def notify():
        owner_memberships = Membership.objects.select_related("user").filter(
            organization=approval.organization,
            role=Membership.Role.OWNER,
            user__is_active=True,
        )
        for membership in owner_memberships:
            create_notification(
                organization=approval.organization,
                recipient=membership.user,
                notification_type=Notification.Type.APPROVAL_REQUEST,
                title="Approval requested",
                message=(
                    f"{approval.stage_record.name} is ready for your approval."
                ),
                dedupe_key=f"approval-request:{approval.pk}",
                related_resource_type="approval",
                related_resource_id=str(approval.pk),
                actor=approval.requested_by,
            )

    transaction.on_commit(
        lambda: _safe_lifecycle_notification(
            target=approval,
            callback=notify,
        )
    )


def schedule_approval_result_notification(approval):
    def notify():
        create_notification(
            organization=approval.organization,
            recipient=approval.requested_by,
            notification_type=Notification.Type.APPROVAL_RESULT,
            title=f"Approval {approval.status}",
            message=(
                f"{approval.stage_record.name} was {approval.status}."
            ),
            dedupe_key=f"approval-result:{approval.pk}:{approval.status}",
            related_resource_type="approval",
            related_resource_id=str(approval.pk),
            actor=approval.decided_by,
        )

    transaction.on_commit(
        lambda: _safe_lifecycle_notification(
            target=approval,
            callback=notify,
        )
    )


def schedule_ai_result_notification(analysis):
    if analysis.status not in {
        AIAnalysis.Status.COMPLETED,
        AIAnalysis.Status.FAILED,
    }:
        return

    def notify():
        completed = analysis.status == AIAnalysis.Status.COMPLETED
        create_notification(
            organization=analysis.organization,
            recipient=analysis.created_by,
            notification_type=(
                Notification.Type.AI_COMPLETION
                if completed
                else Notification.Type.AI_FAILURE
            ),
            title=(
                "AI analysis completed"
                if completed
                else "AI analysis failed"
            ),
            message=(
                f"AI analysis version {analysis.version} "
                f'{"completed" if completed else "failed"}.'
            ),
            dedupe_key=f"ai-result:{analysis.pk}:{analysis.status}",
            related_resource_type="ai_analysis",
            related_resource_id=str(analysis.pk),
            actor=None,
        )

    transaction.on_commit(
        lambda: _safe_lifecycle_notification(
            target=analysis,
            callback=notify,
        )
    )


def schedule_document_scan_notification(document):
    if document.scan_status not in {
        Document.ScanStatus.CLEAN,
        Document.ScanStatus.INFECTED,
        Document.ScanStatus.FAILED,
    }:
        return

    def notify():
        create_notification(
            organization=document.organization,
            recipient=document.created_by,
            notification_type=Notification.Type.DOCUMENT_SCAN_RESULT,
            title="Document scan complete",
            message=(
                f"{document.original_filename} scan result: "
                f"{document.get_scan_status_display().lower()}."
            ),
            dedupe_key=(
                f"document-scan:{document.pk}:{document.scan_status}"
            ),
            related_resource_type="document",
            related_resource_id=str(document.pk),
            actor=None,
        )

    transaction.on_commit(
        lambda: _safe_lifecycle_notification(
            target=document,
            callback=notify,
        )
    )
