import ipaddress
import json
import os
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import connection, transaction
from django.utils import timezone

from core.models import Membership, Organization, User
from cost_control.models import (
    BudgetLine,
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectBudget,
    ProjectCostCode,
)
from cost_control.services import (
    create_budget,
    create_budget_line,
    update_draft_budget,
    update_draft_budget_line,
)
from cost_control.services.foundation import (
    save_cost_code_record,
    save_foundation_record,
)


ALLOW_ENV = "BUILDSIGHT_STAGING_ALLOW_DATA_COMMANDS"
EMAIL_ENV = "STAGING_REVIEW_EMAIL"
PASSWORD_ENV = "STAGING_REVIEW_PASSWORD"

DATASET = "STAGING_SAMPLE_REVIEW_V1"
ORGANIZATION_SLUG = "staging-sample-review"
ORGANIZATION_NAME = "STAGING SAMPLE Review Organization"
REVIEW_FIRST_NAME = "STAGING"
REVIEW_LAST_NAME = "SAMPLE REVIEW ACCOUNT"

ENTITY_CODE = "STAGING-ENTITY"
ENTITY_EXTERNAL_ID = f"{DATASET}:ENTITY"
PROJECT_CODE = "STAGING-PROJECT"
PROJECT_EXTERNAL_ID = f"{DATASET}:PROJECT"
PHASE_CODE = "STAGING-PHASE-01"
PHASE_MARKER = f"{DATASET}:PHASE"
BUDGET_NAME = "STAGING SAMPLE Draft Budget"
BUDGET_MARKER = f"{DATASET}:BUDGET"

COST_CODE_SPECS = (
    {
        "code": "STAGING-1000",
        "name": "STAGING SAMPLE Site Work",
        "original_amount": Decimal("275000.00"),
        "forecast_to_complete": Decimal("250000.00"),
    },
    {
        "code": "STAGING-2000",
        "name": "STAGING SAMPLE Concrete",
        "original_amount": Decimal("640000.00"),
        "forecast_to_complete": Decimal("620000.00"),
    },
    {
        "code": "STAGING-3000",
        "name": "STAGING SAMPLE Mechanical and Electrical",
        "original_amount": Decimal("875000.00"),
        "forecast_to_complete": Decimal("910000.00"),
    },
    {
        "code": "STAGING-9000",
        "name": "STAGING SAMPLE Contingency",
        "original_amount": Decimal("150000.00"),
        "forecast_to_complete": Decimal("125000.00"),
    },
)


def _enabled(value):
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _is_loopback(host):
    normalized = str(host or "").strip().strip("[]").lower()
    if normalized == "localhost":
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def guard_staging_database():
    """Fail closed unless this is the explicitly enabled staging database."""

    if not getattr(settings, "BUILDSIGHT_STAGING", False):
        raise CommandError("Staging data commands require BUILDSIGHT_STAGING=True.")
    if not _enabled(os.getenv(ALLOW_ENV)):
        raise CommandError(f"Set {ALLOW_ENV}=true in this process to continue.")

    database_name = str(connection.settings_dict.get("NAME") or "").strip()
    database_host = str(connection.settings_dict.get("HOST") or "").strip()
    allow_test_database = getattr(
        settings,
        "BUILDSIGHT_ALLOW_STAGING_COMMANDS_ON_TEST_DATABASE",
        False,
    )
    if not allow_test_database:
        if connection.vendor != "postgresql":
            raise CommandError("Staging data commands require PostgreSQL.")
        if "staging" not in database_name.lower():
            raise CommandError(
                "The staging database NAME must contain the word 'staging'."
            )
        if not database_host or _is_loopback(database_host):
            raise CommandError(
                "Staging data commands require a non-loopback database host."
            )

    return {
        "database_vendor": connection.vendor,
        "database_guard": "test" if allow_test_database else "staging",
    }


def _review_credentials():
    email = User.objects.normalize_email(os.getenv(EMAIL_ENV, "")).strip().lower()
    password = os.getenv(PASSWORD_ENV, "")
    if not email:
        raise CommandError(f"Set {EMAIL_ENV} in this process to continue.")
    try:
        validate_email(email)
    except ValidationError as error:
        raise CommandError(f"{EMAIL_ENV} must be a valid email address.") from error
    if not password:
        raise CommandError(f"Set {PASSWORD_ENV} in this process to continue.")

    candidate = User(
        email=email,
        first_name=REVIEW_FIRST_NAME,
        last_name=REVIEW_LAST_NAME,
    )
    try:
        validate_password(password, user=candidate)
    except ValidationError as error:
        raise CommandError(
            f"{PASSWORD_ENV} does not satisfy the configured password policy."
        ) from error
    return email, password


def _organization():
    organization = Organization.objects.filter(slug=ORGANIZATION_SLUG).first()
    if organization is None:
        organization = Organization(
            slug=ORGANIZATION_SLUG,
            name=ORGANIZATION_NAME,
        )
    elif organization.name != ORGANIZATION_NAME:
        raise CommandError(
            "The reserved staging organization slug belongs to an unlabeled record."
        )
    organization.name = ORGANIZATION_NAME
    organization.timezone_name = "America/Los_Angeles"
    organization.allow_preclosing_finance = False
    organization.preclosing_finance_approved_by = None
    organization.preclosing_finance_approved_at = None
    organization.save()
    return organization


def _review_user(*, organization, email, password):
    existing_memberships = list(
        Membership.objects.filter(organization=organization).select_related("user")
    )
    if any(membership.user.email != email for membership in existing_memberships):
        raise CommandError(
            "The reserved staging organization contains an unexpected account."
        )

    user = User.objects.filter(email=email).first()
    if user is None:
        user = User(email=email)
    elif (
        user.first_name != REVIEW_FIRST_NAME
        or user.last_name != REVIEW_LAST_NAME
    ):
        raise CommandError(
            "The configured staging review email belongs to an unlabeled account."
        )

    try:
        existing_membership = user.membership
    except Membership.DoesNotExist:
        existing_membership = None
    if (
        existing_membership is not None
        and existing_membership.organization_id != organization.pk
    ):
        raise CommandError(
            "The labeled staging review account belongs to another organization."
        )

    user.first_name = REVIEW_FIRST_NAME
    user.last_name = REVIEW_LAST_NAME
    user.email_verified_at = user.email_verified_at or timezone.now()
    user.is_active = True
    user.is_staff = False
    user.is_superuser = False
    user.set_password(password)
    user.save()
    user.groups.clear()
    user.user_permissions.clear()

    Membership.objects.update_or_create(
        user=user,
        defaults={
            "organization": organization,
            "role": Membership.Role.OWNER,
        },
    )
    return user


def _labeled_foundation_record(
    model,
    *,
    organization,
    lookup,
    values,
    marker_field,
    marker_value,
    cost_code=False,
):
    instance = model.objects.for_org(organization).filter(**lookup).first()
    if instance is None:
        instance = model(organization=organization, **lookup)
    elif getattr(instance, marker_field) != marker_value:
        raise CommandError(
            f"Reserved {model.__name__} data collides with an unlabeled record."
        )
    for field_name, value in values.items():
        setattr(instance, field_name, value)
    saver = save_cost_code_record if cost_code else save_foundation_record
    return saver(instance)


def _entity(*, organization):
    return _labeled_foundation_record(
        Entity,
        organization=organization,
        lookup={"code": ENTITY_CODE},
        values={
            "legal_name": "STAGING SAMPLE Review Holdings LLC",
            "display_name": "STAGING SAMPLE Review Entity",
            "entity_type": "STAGING SAMPLE Limited Liability Company",
            "status": Entity.Status.ACTIVE,
            "external_id": ENTITY_EXTERNAL_ID,
            "notes": "STAGING SAMPLE synthetic data only.",
        },
        marker_field="external_id",
        marker_value=ENTITY_EXTERNAL_ID,
    )


def _project(*, organization, entity):
    return _labeled_foundation_record(
        Project,
        organization=organization,
        lookup={"code": PROJECT_CODE},
        values={
            "entity": entity,
            "name": "STAGING SAMPLE Review Project",
            "description": "STAGING SAMPLE synthetic cost-control project.",
            "project_type": "STAGING SAMPLE Ground-up Development",
            "status": Project.Status.ACTIVE,
            "currency": "USD",
            "timezone": "America/Los_Angeles",
            "start_date": None,
            "target_completion_date": None,
            "external_id": PROJECT_EXTERNAL_ID,
        },
        marker_field="external_id",
        marker_value=PROJECT_EXTERNAL_ID,
    )


def _phase(*, organization, project):
    return _labeled_foundation_record(
        Phase,
        organization=organization,
        lookup={"project": project, "code": PHASE_CODE},
        values={
            "name": "STAGING SAMPLE Preconstruction Phase",
            "description": PHASE_MARKER,
            "sort_order": 10,
            "status": Phase.Status.ACTIVE,
            "start_date": None,
            "target_end_date": None,
            "actual_end_date": None,
        },
        marker_field="description",
        marker_value=PHASE_MARKER,
    )


def _cost_code(*, organization, spec, sort_order):
    marker = f"{DATASET}:COST_CODE:{spec['code']}"
    return _labeled_foundation_record(
        CostCode,
        organization=organization,
        lookup={"code": spec["code"]},
        values={
            "parent": None,
            "name": spec["name"],
            "description": "STAGING SAMPLE synthetic cost code.",
            "sort_order": sort_order,
            "is_active": True,
            "external_id": marker,
        },
        marker_field="external_id",
        marker_value=marker,
        cost_code=True,
    )


def _assignment(*, organization, project, phase, cost_code, sort_order):
    marker = f"{DATASET}:ASSIGNMENT:{cost_code.code}"
    return _labeled_foundation_record(
        ProjectCostCode,
        organization=organization,
        lookup={
            "project": project,
            "phase": phase,
            "cost_code": cost_code,
        },
        values={
            "project_alias": cost_code.name,
            "description_override": marker,
            "sort_order": sort_order,
            "is_active": True,
        },
        marker_field="description_override",
        marker_value=marker,
    )


def _budget(*, organization, owner, project):
    budget = ProjectBudget.objects.for_org(organization).filter(
        project=project,
        version_number=1,
    ).first()
    if budget is None:
        return create_budget(
            organization=organization,
            actor=owner,
            project=project,
            name=BUDGET_NAME,
            version_number=1,
            notes=BUDGET_MARKER,
        )
    if budget.name != BUDGET_NAME or budget.notes != BUDGET_MARKER:
        raise CommandError(
            "Reserved staging budget version collides with an unlabeled record."
        )
    if budget.status != ProjectBudget.Status.DRAFT:
        raise CommandError("The STAGING SAMPLE budget is no longer a draft.")
    return update_draft_budget(
        organization=organization,
        actor=owner,
        budget=budget,
        name=BUDGET_NAME,
        version_number=1,
        currency="USD",
        notes=BUDGET_MARKER,
    )


def _budget_line(*, organization, owner, budget, assignment, spec, sort_order):
    line = BudgetLine.objects.for_org(organization).filter(
        budget=budget,
        project_cost_code=assignment,
    ).first()
    notes = f"{DATASET}:BUDGET_LINE:{spec['code']}"
    if line is None:
        return create_budget_line(
            organization=organization,
            actor=owner,
            budget=budget,
            project_cost_code=assignment,
            original_amount=spec["original_amount"],
            forecast_to_complete=spec["forecast_to_complete"],
            notes=notes,
            sort_order=sort_order,
        )
    if not line.notes.startswith(f"{DATASET}:BUDGET_LINE:"):
        raise CommandError(
            "Reserved staging budget line collides with an unlabeled record."
        )
    if not line.is_active:
        raise CommandError("A STAGING SAMPLE budget line was deactivated.")
    return update_draft_budget_line(
        organization=organization,
        actor=owner,
        line=line,
        original_amount=spec["original_amount"],
        forecast_to_complete=spec["forecast_to_complete"],
        notes=notes,
        sort_order=sort_order,
    )


class Command(BaseCommand):
    help = "Create the guarded, synthetic STAGING SAMPLE review dataset."

    def handle(self, *args, **options):
        guard = guard_staging_database()
        email, password = _review_credentials()

        with transaction.atomic():
            organization = _organization()
            owner = _review_user(
                organization=organization,
                email=email,
                password=password,
            )
            entity = _entity(organization=organization)
            project = _project(organization=organization, entity=entity)
            phase = _phase(organization=organization, project=project)

            assignments = []
            for index, spec in enumerate(COST_CODE_SPECS, start=1):
                sort_order = index * 10
                cost_code = _cost_code(
                    organization=organization,
                    spec=spec,
                    sort_order=sort_order,
                )
                assignments.append((
                    spec,
                    _assignment(
                        organization=organization,
                        project=project,
                        phase=phase,
                        cost_code=cost_code,
                        sort_order=sort_order,
                    ),
                ))

            budget = _budget(
                organization=organization,
                owner=owner,
                project=project,
            )
            for index, (spec, assignment) in enumerate(assignments, start=1):
                _budget_line(
                    organization=organization,
                    owner=owner,
                    budget=budget,
                    assignment=assignment,
                    spec=spec,
                    sort_order=index * 10,
                )

        self.stdout.write(json.dumps({
            **guard,
            "dataset": DATASET,
            "organization_slug": ORGANIZATION_SLUG,
            "review_account_label": (
                f"{REVIEW_FIRST_NAME} {REVIEW_LAST_NAME}"
            ),
            "cost_code_count": len(COST_CODE_SPECS),
            "budget_line_count": len(COST_CODE_SPECS),
            "budget_original_total": format(
                sum(
                    (spec["original_amount"] for spec in COST_CODE_SPECS),
                    Decimal("0.00"),
                ),
                ".2f",
            ),
        }, sort_keys=True))
