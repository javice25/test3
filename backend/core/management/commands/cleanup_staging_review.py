import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.deletion import ProtectedError

from core.models import AuditEvent, Membership, Organization
from cost_control.models import (
    BudgetLine,
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectBudget,
    ProjectCostCode,
)

from .seed_staging_review import (
    BUDGET_MARKER,
    BUDGET_NAME,
    COST_CODE_SPECS,
    DATASET,
    ENTITY_CODE,
    ENTITY_EXTERNAL_ID,
    ORGANIZATION_NAME,
    ORGANIZATION_SLUG,
    PHASE_CODE,
    PHASE_MARKER,
    PROJECT_CODE,
    PROJECT_EXTERNAL_ID,
    REVIEW_FIRST_NAME,
    REVIEW_LAST_NAME,
    guard_staging_database,
)


def _unexpected_codes(queryset, allowed_codes):
    actual_codes = set(queryset.values_list("code", flat=True))
    return sorted(actual_codes - set(allowed_codes))


def _guard_reserved_graph(organization):
    if organization.name != ORGANIZATION_NAME:
        raise CommandError(
            "The reserved staging organization slug belongs to an unlabeled record."
        )

    memberships = list(
        Membership.objects.filter(organization=organization).select_related("user")
    )
    if len(memberships) > 1:
        raise CommandError(
            "The reserved staging organization contains unexpected accounts."
        )
    if memberships:
        user = memberships[0].user
        if (
            user.first_name != REVIEW_FIRST_NAME
            or user.last_name != REVIEW_LAST_NAME
        ):
            raise CommandError(
                "The reserved staging organization contains an unlabeled account."
            )

    model_code_checks = (
        (
            "entities",
            Entity.objects.for_org(organization),
            {ENTITY_CODE},
        ),
        (
            "projects",
            Project.objects.for_org(organization),
            {PROJECT_CODE},
        ),
        (
            "phases",
            Phase.objects.for_org(organization),
            {PHASE_CODE},
        ),
        (
            "cost codes",
            CostCode.objects.for_org(organization),
            {spec["code"] for spec in COST_CODE_SPECS},
        ),
    )
    for label, queryset, allowed_codes in model_code_checks:
        unexpected = _unexpected_codes(queryset, allowed_codes)
        if unexpected:
            raise CommandError(
                f"Unexpected STAGING SAMPLE {label} prevent cleanup."
            )

    if Entity.objects.for_org(organization).exclude(
        external_id=ENTITY_EXTERNAL_ID
    ).exists():
        raise CommandError(
            "Unlabeled STAGING SAMPLE entities prevent cleanup."
        )
    if Project.objects.for_org(organization).exclude(
        external_id=PROJECT_EXTERNAL_ID
    ).exists():
        raise CommandError(
            "Unlabeled STAGING SAMPLE projects prevent cleanup."
        )
    if Phase.objects.for_org(organization).exclude(
        description=PHASE_MARKER
    ).exists():
        raise CommandError(
            "Unlabeled STAGING SAMPLE phases prevent cleanup."
        )
    for spec in COST_CODE_SPECS:
        expected_marker = f"{DATASET}:COST_CODE:{spec['code']}"
        if CostCode.objects.for_org(organization).filter(
            code=spec["code"]
        ).exclude(external_id=expected_marker).exists():
            raise CommandError(
                "Unlabeled STAGING SAMPLE cost codes prevent cleanup."
            )

    projects = Project.objects.for_org(organization).filter(code=PROJECT_CODE)
    phases = Phase.objects.for_org(organization).filter(code=PHASE_CODE)
    cost_codes = CostCode.objects.for_org(organization).filter(
        code__in=[spec["code"] for spec in COST_CODE_SPECS]
    )
    assignments = ProjectCostCode.objects.for_org(organization)
    if assignments.exclude(
        project__in=projects,
        phase__in=phases,
        cost_code__in=cost_codes,
    ).exists():
        raise CommandError(
            "Unexpected STAGING SAMPLE project cost-code assignments prevent cleanup."
        )
    for spec in COST_CODE_SPECS:
        expected_marker = f"{DATASET}:ASSIGNMENT:{spec['code']}"
        if assignments.filter(cost_code__code=spec["code"]).exclude(
            description_override=expected_marker
        ).exists():
            raise CommandError(
                "Unlabeled STAGING SAMPLE assignments prevent cleanup."
            )

    budgets = ProjectBudget.objects.for_org(organization)
    if budgets.exclude(
        project__in=projects,
        name=BUDGET_NAME,
        notes=BUDGET_MARKER,
        version_number=1,
    ).exists():
        raise CommandError(
            "Unexpected STAGING SAMPLE budgets prevent cleanup."
        )
    lines = BudgetLine.objects.for_org(organization)
    if lines.exclude(
        budget__in=budgets,
        project_cost_code__in=assignments,
        notes__startswith=f"{DATASET}:BUDGET_LINE:",
    ).exists():
        raise CommandError(
            "Unexpected STAGING SAMPLE budget lines prevent cleanup."
        )

    allowed_object_ids = {
        str(organization.pk),
        *(str(membership.pk) for membership in memberships),
        *(str(membership.user_id) for membership in memberships),
        *(str(value) for value in Entity.objects.for_org(organization).values_list(
            "pk", flat=True
        )),
        *(str(value) for value in Project.objects.for_org(organization).values_list(
            "pk", flat=True
        )),
        *(str(value) for value in Phase.objects.for_org(organization).values_list(
            "pk", flat=True
        )),
        *(str(value) for value in CostCode.objects.for_org(organization).values_list(
            "pk", flat=True
        )),
        *(str(value) for value in assignments.values_list("pk", flat=True)),
        *(str(value) for value in budgets.values_list("pk", flat=True)),
        *(str(value) for value in lines.values_list("pk", flat=True)),
    }
    if AuditEvent._base_manager.filter(organization=organization).exclude(
        object_id__in=allowed_object_ids
    ).exists():
        raise CommandError(
            "Unexpected STAGING SAMPLE audit targets prevent cleanup."
        )

    return {
        "memberships": memberships,
        "assignments": assignments,
        "budgets": budgets,
        "lines": lines,
    }


class Command(BaseCommand):
    help = "Remove only the guarded, synthetic STAGING SAMPLE review dataset."

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirm-staging-sample",
            action="store_true",
            help=(
                "Confirm removal of the reserved STAGING SAMPLE review "
                "dataset."
            ),
        )

    def handle(self, *args, **options):
        if not options.get("confirm_staging_sample"):
            raise CommandError(
                "Pass --confirm-staging-sample to remove the reserved dataset."
            )
        guard = guard_staging_database()

        with transaction.atomic():
            organization = (
                Organization.objects.select_for_update()
                .filter(slug=ORGANIZATION_SLUG)
                .first()
            )
            if organization is None:
                result = {
                    **guard,
                    "dataset": DATASET,
                    "organization_slug": ORGANIZATION_SLUG,
                    "removed": False,
                }
            else:
                graph = _guard_reserved_graph(organization)
                memberships = graph["memberships"]
                review_user = memberships[0].user if memberships else None

                counts = {
                    "budget_lines": graph["lines"].count(),
                    "budgets": graph["budgets"].count(),
                    "assignments": graph["assignments"].count(),
                    "cost_codes": CostCode.objects.for_org(
                        organization
                    ).count(),
                    "phases": Phase.objects.for_org(organization).count(),
                    "projects": Project.objects.for_org(organization).count(),
                    "entities": Entity.objects.for_org(organization).count(),
                    "audit_events": AuditEvent._base_manager.filter(
                        organization=organization
                    ).count(),
                }

                try:
                    graph["lines"].delete()
                    graph["budgets"].delete()
                    graph["assignments"].delete()
                    Phase.objects.for_org(organization).delete()
                    CostCode.objects.for_org(organization).delete()
                    Project.objects.for_org(organization).delete()
                    Entity.objects.for_org(organization).delete()
                    # Audit events are immutable during application operation.
                    # This guarded command intentionally removes only events
                    # whose targets were proven to be in the reserved graph.
                    AuditEvent._base_manager.filter(
                        organization=organization
                    ).delete()
                    Membership.objects.filter(organization=organization).delete()
                    organization.delete()
                    if review_user is not None:
                        review_user.delete()
                except ProtectedError as error:
                    raise CommandError(
                        "Unexpected protected STAGING SAMPLE data prevented cleanup."
                    ) from error

                result = {
                    **guard,
                    "dataset": DATASET,
                    "organization_slug": ORGANIZATION_SLUG,
                    "removed": True,
                    "removed_counts": counts,
                }

        self.stdout.write(json.dumps(result, sort_keys=True))
