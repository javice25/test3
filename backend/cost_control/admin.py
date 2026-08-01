from django.contrib import admin

from .models import CostCode, Entity, Phase, Project, ProjectCostCode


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
