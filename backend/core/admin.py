from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (
    Approval,
    AuditEvent,
    FinancialScenario,
    Invitation,
    Membership,
    Opportunity,
    Organization,
    Parcel,
    StageRecord,
    StageTransition,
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
admin.site.register(Parcel, ReadOnlyLifecycleAdmin)
admin.site.register(StageRecord, ReadOnlyLifecycleAdmin)
admin.site.register(StageTransition, ReadOnlyLifecycleAdmin)
admin.site.register(AuditEvent, ReadOnlyLifecycleAdmin)
admin.site.register(FinancialScenario, ReadOnlyLifecycleAdmin)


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
