from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .job_services import queue_health
from .models import (
    AIAnalysis,
    Acquisition,
    AcquisitionChecklistItem,
    AcquisitionContact,
    AcquisitionGateApproval,
    Approval,
    AuditEvent,
    Comment,
    Document,
    ExportRecord,
    FinancialScenario,
    Invitation,
    Job,
    Membership,
    Notification,
    Opportunity,
    OpportunityAssignment,
    Organization,
    Parcel,
    StageRecord,
    StageTransition,
    Task,
    User,
)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ["email"]
    list_display = ["email", "email_verified_at", "is_staff", "is_active"]
    search_fields = ["email", "first_name", "last_name"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Profile",
            {"fields": ("first_name", "last_name", "email_verified_at")},
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2", "is_staff"),
            },
        ),
    )


admin.site.register(Organization)
admin.site.register(Membership)
admin.site.register(Invitation)


class ReadOnlyLifecycleAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Opportunity, ReadOnlyLifecycleAdmin)
admin.site.register(OpportunityAssignment, ReadOnlyLifecycleAdmin)
admin.site.register(Parcel, ReadOnlyLifecycleAdmin)
admin.site.register(StageRecord, ReadOnlyLifecycleAdmin)
admin.site.register(StageTransition, ReadOnlyLifecycleAdmin)
admin.site.register(AuditEvent, ReadOnlyLifecycleAdmin)
admin.site.register(FinancialScenario, ReadOnlyLifecycleAdmin)
admin.site.register(Acquisition, ReadOnlyLifecycleAdmin)
admin.site.register(AcquisitionContact, ReadOnlyLifecycleAdmin)
admin.site.register(AcquisitionChecklistItem, ReadOnlyLifecycleAdmin)
admin.site.register(AcquisitionGateApproval, ReadOnlyLifecycleAdmin)


@admin.register(Task)
class TaskAdmin(ReadOnlyLifecycleAdmin):
    list_display = [
        "title",
        "status",
        "priority",
        "organization",
        "opportunity",
        "assignee",
        "due_at",
        "completed_at",
    ]
    list_filter = ["status", "priority", "due_at", "completed_at"]
    search_fields = [
        "title",
        "created_by__email",
        "assignee__user__email",
        "organization__name",
        "opportunity__name",
    ]
    list_select_related = [
        "organization",
        "opportunity",
        "assignee",
        "assignee__user",
    ]


@admin.register(Comment)
class CommentAdmin(ReadOnlyLifecycleAdmin):
    list_display = [
        "author",
        "organization",
        "opportunity",
        "task",
        "created_at",
        "edited_at",
    ]
    search_fields = [
        "author__email",
        "organization__name",
        "opportunity__name",
        "task__title",
    ]
    list_select_related = [
        "author",
        "organization",
        "opportunity",
        "task",
    ]


@admin.register(Notification)
class NotificationAdmin(ReadOnlyLifecycleAdmin):
    list_display = [
        "notification_type",
        "recipient",
        "organization",
        "read_at",
        "email_status",
        "created_at",
    ]
    list_filter = [
        "notification_type",
        "email_status",
        "read_at",
        "created_at",
    ]
    search_fields = [
        "recipient__email",
        "organization__name",
        "dedupe_key",
        "related_resource_type",
        "related_resource_id",
    ]
    list_select_related = ["recipient", "organization"]


@admin.register(Document)
class DocumentAdmin(ReadOnlyLifecycleAdmin):
    exclude = ["storage_key"]
    list_display = [
        "original_filename",
        "version",
        "is_current",
        "scan_status",
        "organization",
        "opportunity",
        "created_by",
        "created_at",
        "archived_at",
    ]
    list_filter = [
        "scan_status",
        "is_current",
        "extension",
        "created_at",
        "archived_at",
    ]
    search_fields = [
        "original_filename",
        "sha256",
        "created_by__email",
        "organization__name",
        "opportunity__name",
    ]
    ordering = ["-created_at"]
    list_select_related = [
        "organization",
        "opportunity",
        "created_by",
    ]


@admin.register(ExportRecord)
class ExportRecordAdmin(ReadOnlyLifecycleAdmin):
    exclude = ["storage_key", "request_snapshot"]
    list_display = [
        "export_type",
        "status",
        "organization",
        "opportunity",
        "requested_by",
        "approved_at",
        "created_at",
        "expires_at",
    ]
    list_filter = [
        "export_type",
        "file_format",
        "status",
        "approved_at",
        "created_at",
        "expires_at",
    ]
    search_fields = [
        "filename",
        "sha256",
        "requested_by__email",
        "approved_by__email",
        "organization__name",
        "opportunity__name",
    ]
    ordering = ["-created_at"]
    list_select_related = [
        "organization",
        "opportunity",
        "requested_by",
        "approved_by",
    ]


@admin.register(AIAnalysis)
class AIAnalysisAdmin(ReadOnlyLifecycleAdmin):
    list_display = [
        "opportunity",
        "version",
        "status",
        "review_status",
        "provider",
        "model_name",
        "estimated_cost_usd",
        "created_by",
        "created_at",
    ]
    list_filter = [
        "status",
        "review_status",
        "provider",
        "model_name",
        "created_at",
    ]
    search_fields = [
        "opportunity__name",
        "created_by__email",
        "idempotency_key",
        "input_hash",
        "result_hash",
    ]
    ordering = ["-created_at"]
    list_select_related = ["organization", "opportunity", "created_by"]


@admin.register(Approval)
class ApprovalAdmin(ReadOnlyLifecycleAdmin):
    list_display = [
        "opportunity",
        "stage_record",
        "attempt",
        "status",
        "requested_by",
        "requested_at",
        "stale_at",
    ]
    list_filter = ["status", "stale_at", "stage_record__key"]
    search_fields = [
        "opportunity__name",
        "requested_by__email",
        "decided_by__email",
    ]


@admin.register(Job)
class JobAdmin(ReadOnlyLifecycleAdmin):
    list_display = [
        "job_type",
        "status",
        "organization",
        "progress",
        "attempts",
        "created_by",
        "created_at",
        "updated_at",
        "expires_at",
    ]
    list_filter = ["job_type", "status", "created_at", "expires_at"]
    search_fields = [
        "idempotency_key",
        "related_resource_type",
        "related_resource_id",
        "created_by__email",
        "organization__name",
    ]
    ordering = ["-created_at"]
    list_select_related = ["organization", "created_by"]

    def changelist_view(self, request, extra_context=None):
        health = queue_health()
        context = {
            **(extra_context or {}),
            "queue_health": health,
            "title": (
                f"Background jobs - {health.get('queue', 'configured')} queue "
                f"{str(health.get('status', 'unknown')).lower()}, "
                f"{health.get('worker_count', 0)} worker(s)"
            ),
        }
        return super().changelist_view(request, extra_context=context)
