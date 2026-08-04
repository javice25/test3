from django.contrib import admin

from .models import (
    BudgetLine,
    CommitmentLine,
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectBudget,
    ProjectCommitment,
    ProjectCostCode,
    Vendor,
    VendorContact,
)


class ReadOnlyFinancialAdmin(admin.ModelAdmin):
    """Expose financial history for support without mutation backdoors."""

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Entity)
class EntityAdmin(admin.ModelAdmin):
    list_display = [
        "code",
        "legal_name",
        "display_name",
        "entity_type",
        "status",
        "organization",
        "updated_at",
    ]
    list_filter = ["organization", "status", "entity_type"]
    search_fields = [
        "code",
        "legal_name",
        "display_name",
        "external_id",
        "organization__name",
    ]
    ordering = ["organization", "code"]
    list_select_related = ["organization"]


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = [
        "code",
        "name",
        "organization",
        "entity",
        "project_type",
        "status",
        "currency",
        "timezone",
        "updated_at",
    ]
    list_filter = [
        "organization",
        "entity",
        "status",
        "project_type",
        "currency",
    ]
    search_fields = [
        "code",
        "name",
        "external_id",
        "entity__code",
        "entity__legal_name",
        "organization__name",
    ]
    ordering = ["organization", "code"]
    list_select_related = ["organization", "entity"]
    autocomplete_fields = ["entity"]


@admin.register(Phase)
class PhaseAdmin(admin.ModelAdmin):
    list_display = [
        "code",
        "name",
        "organization",
        "project",
        "sort_order",
        "status",
        "start_date",
        "target_end_date",
        "actual_end_date",
    ]
    list_filter = ["organization", "project", "status"]
    search_fields = [
        "code",
        "name",
        "project__code",
        "project__name",
        "organization__name",
    ]
    ordering = ["organization", "project", "sort_order", "code"]
    list_select_related = ["organization", "project"]
    autocomplete_fields = ["project"]


@admin.register(CostCode)
class CostCodeAdmin(admin.ModelAdmin):
    list_display = [
        "code",
        "name",
        "organization",
        "parent",
        "sort_order",
        "is_active",
        "updated_at",
    ]
    list_filter = ["organization", "is_active"]
    search_fields = [
        "code",
        "name",
        "external_id",
        "organization__name",
    ]
    ordering = ["organization", "sort_order", "code"]
    list_select_related = ["organization", "parent"]
    autocomplete_fields = ["parent"]


@admin.register(ProjectCostCode)
class ProjectCostCodeAdmin(admin.ModelAdmin):
    list_display = [
        "project",
        "phase",
        "cost_code",
        "project_alias",
        "organization",
        "sort_order",
        "is_active",
        "updated_at",
    ]
    list_filter = [
        "organization",
        "project",
        "phase",
        "is_active",
    ]
    search_fields = [
        "project__code",
        "project__name",
        "phase__code",
        "phase__name",
        "cost_code__code",
        "cost_code__name",
        "project_alias",
        "organization__name",
    ]
    ordering = ["organization", "project", "phase", "sort_order"]
    list_select_related = [
        "organization",
        "project",
        "phase",
        "cost_code",
    ]
    autocomplete_fields = ["project", "phase", "cost_code"]


@admin.register(ProjectBudget)
class ProjectBudgetAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "project",
        "version_number",
        "status",
        "currency",
        "organization",
        "activated_at",
        "archived_at",
        "updated_at",
    ]
    list_filter = [
        "organization",
        "project",
        "status",
        "currency",
    ]
    search_fields = [
        "name",
        "project__code",
        "project__name",
        "organization__name",
    ]
    ordering = ["organization", "project", "-version_number"]
    list_select_related = [
        "organization",
        "project",
        "activated_by",
        "archived_by",
    ]
    autocomplete_fields = ["project"]
    readonly_fields = [
        "activated_at",
        "activated_by",
        "archived_at",
        "archived_by",
        "created_at",
        "updated_at",
    ]


@admin.register(BudgetLine)
class BudgetLineAdmin(admin.ModelAdmin):
    list_display = [
        "budget",
        "project_cost_code",
        "original_amount",
        "forecast_to_complete",
        "sort_order",
        "is_active",
        "organization",
        "updated_at",
    ]
    list_filter = [
        "organization",
        "budget__project",
        "budget__status",
        "is_active",
    ]
    search_fields = [
        "budget__name",
        "budget__project__code",
        "budget__project__name",
        "project_cost_code__project_alias",
        "project_cost_code__cost_code__code",
        "project_cost_code__cost_code__name",
        "organization__name",
    ]
    ordering = ["organization", "budget", "sort_order", "id"]
    list_select_related = [
        "organization",
        "budget",
        "budget__project",
        "project_cost_code",
        "project_cost_code__cost_code",
    ]
    autocomplete_fields = ["budget", "project_cost_code"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(Vendor)
class VendorAdmin(ReadOnlyFinancialAdmin):
    list_display = [
        "vendor_code",
        "display_name",
        "vendor_type",
        "organization",
        "is_active",
        "updated_at",
        "updated_by",
    ]
    list_filter = ["organization", "vendor_type", "is_active"]
    search_fields = [
        "vendor_code",
        "legal_name",
        "display_name",
        "email",
        "organization__name",
    ]
    ordering = ["organization", "vendor_code"]
    list_select_related = ["organization", "created_by", "updated_by"]


@admin.register(VendorContact)
class VendorContactAdmin(ReadOnlyFinancialAdmin):
    list_display = [
        "last_name",
        "first_name",
        "vendor",
        "organization",
        "is_primary",
        "is_active",
        "updated_at",
    ]
    list_filter = ["organization", "is_primary", "is_active"]
    search_fields = [
        "first_name",
        "last_name",
        "email",
        "vendor__vendor_code",
        "vendor__display_name",
    ]
    ordering = ["organization", "vendor", "last_name", "first_name"]
    list_select_related = [
        "organization",
        "vendor",
        "created_by",
        "updated_by",
    ]


@admin.register(ProjectCommitment)
class ProjectCommitmentAdmin(ReadOnlyFinancialAdmin):
    list_display = [
        "commitment_number",
        "title",
        "project",
        "vendor",
        "status",
        "current_amount",
        "currency",
        "organization",
        "updated_at",
    ]
    list_filter = [
        "organization",
        "project",
        "vendor",
        "status",
        "commitment_type",
        "currency",
    ]
    search_fields = [
        "commitment_number",
        "title",
        "project__code",
        "project__name",
        "vendor__vendor_code",
        "vendor__display_name",
        "external_reference",
    ]
    ordering = ["organization", "project", "commitment_number"]
    list_select_related = [
        "organization",
        "project",
        "vendor",
        "created_by",
        "updated_by",
        "executed_by",
        "voided_by",
    ]


@admin.register(CommitmentLine)
class CommitmentLineAdmin(ReadOnlyFinancialAdmin):
    list_display = [
        "commitment",
        "line_number",
        "project_cost_code",
        "amount",
        "is_active",
        "organization",
        "updated_at",
    ]
    list_filter = [
        "organization",
        "commitment__project",
        "commitment__status",
        "is_active",
    ]
    search_fields = [
        "commitment__commitment_number",
        "commitment__title",
        "description",
        "project_cost_code__cost_code__code",
        "project_cost_code__cost_code__name",
    ]
    ordering = ["organization", "commitment", "line_number"]
    list_select_related = [
        "organization",
        "commitment",
        "commitment__project",
        "project_cost_code",
        "project_cost_code__cost_code",
        "created_by",
        "updated_by",
    ]
