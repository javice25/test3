import ipaddress
import json
import os
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from core.models import (
    Invitation,
    Membership,
    Opportunity,
    Organization,
    Parcel,
    User,
)
from core.services import invitation_token_hash
from cost_control.models import (
    BudgetLine,
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectBudget,
    ProjectCostCode,
)
from cost_control.services import create_budget
from cost_control.services.foundation import (
    save_cost_code_record,
    save_foundation_record,
)


DATABASE_PREFIX = "buildsight_integration_client_shell_"
ALLOW_ENV = "BUILDSIGHT_INTEGRATION_ALLOW_SEED"
SEED_ENV = "BUILDSIGHT_INTEGRATION_SEED_JSON"
PRODUCT_MODE_ENV = "BUILDSIGHT_PRODUCT_MODE_OVERRIDES"

PRIMARY_ORG_SLUG = "int-client-shell-cost-control"
FOREIGN_ORG_SLUG = "int-client-shell-foreign"
LEGACY_ORG_SLUG = "int-client-shell-legacy"
EXPECTED_PRODUCT_OVERRIDES = {
    f"slug:{PRIMARY_ORG_SLUG}": "COST_CONTROL",
    f"slug:{FOREIGN_ORG_SLUG}": "COST_CONTROL",
    f"slug:{LEGACY_ORG_SLUG}": "LEGACY_OPPORTUNITIES",
}

ENTITY_CODE = "INT-CS-ENTITY"
PROJECT_CODE = "INT-CS-PROJECT"
PHASE_CODE = "INT-CS-PHASE"
ASSIGNED_COST_CODE = "INT-CS-1000"
UNASSIGNED_COST_CODE = "INT-CS-2000"
BUDGET_NAME = "INT Client Shell Draft Budget"
FOREIGN_ENTITY_CODE = "INT-CS-FOREIGN-ENTITY"
FOREIGN_ENTITY_ID = uuid.UUID("9d8c6518-1795-4e19-96b6-34c65d54d020")
LEGACY_OPPORTUNITY_CODE = "INT-CS-LEGACY-OPP"

REQUIRED_IDENTITIES = (
    "owner",
    "viewer",
    "foreign_owner",
    "legacy_owner",
    "invitee",
    "legacy_invitee",
)
EXPECTED_EMAILS = {
    "owner": "int-client-shell-owner@example.test",
    "viewer": "int-client-shell-viewer@example.test",
    "foreign_owner": "int-client-shell-foreign-owner@example.test",
    "legacy_owner": "int-client-shell-legacy-owner@example.test",
    "invitee": "int-client-shell-invitee@example.test",
    "legacy_invitee": "int-client-shell-legacy-invitee@example.test",
}
USER_MARKER = "ClientShellIntegration"
INTEGRATION_ORG_SLUGS = frozenset({
    PRIMARY_ORG_SLUG,
    FOREIGN_ORG_SLUG,
    LEGACY_ORG_SLUG,
})


def _database_identity():
    database = str(connection.settings_dict.get("NAME") or "").strip()
    host = str(connection.settings_dict.get("HOST") or "").strip()
    return database, host


def _is_loopback_host(host):
    normalized = host.strip().strip("[]").lower()
    if normalized == "localhost":
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def _guard_database():
    database, host = _database_identity()
    if connection.vendor != "postgresql":
        raise CommandError("Integration seeding requires PostgreSQL.")
    if not database.startswith(DATABASE_PREFIX):
        raise CommandError(
            f"Database name must start with {DATABASE_PREFIX!r}."
        )
    if not _is_loopback_host(host):
        raise CommandError("Integration seeding requires a loopback database host.")
    if not settings.DEBUG:
        raise CommandError("Integration seeding is disabled when Django DEBUG is false.")
    if os.getenv(ALLOW_ENV, "").strip() != "1":
        raise CommandError(f"Set {ALLOW_ENV}=1 in this process to continue.")
    return database, host


def _load_json_env(name):
    raw_value = os.getenv(name, "")
    if not raw_value.strip():
        raise CommandError(f"Set {name} to the documented JSON object.")
    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError as error:
        raise CommandError(f"{name} must contain valid JSON.") from error
    if not isinstance(payload, dict):
        raise CommandError(f"{name} must contain a JSON object.")
    return payload


def _validate_product_override():
    overrides = _load_json_env(PRODUCT_MODE_ENV)
    for key, expected_mode in EXPECTED_PRODUCT_OVERRIDES.items():
        mode = str(overrides.get(key, "")).strip().upper()
        if mode != expected_mode:
            raise CommandError(
                f"{PRODUCT_MODE_ENV} must map {key!r} to {expected_mode!r}."
            )


def _validate_identity(
    name,
    value,
    *,
    password_required=True,
    token_required=False,
):
    if not isinstance(value, dict):
        raise CommandError(f"{SEED_ENV}.{name} must be a JSON object.")
    email = str(value.get("email") or "").strip().lower()
    password = str(value.get("password") or "")
    if email != EXPECTED_EMAILS[name]:
        raise CommandError(
            f"{SEED_ENV}.{name}.email must be {EXPECTED_EMAILS[name]!r}."
        )
    if password_required and len(password) < 12:
        raise CommandError(
            f"{SEED_ENV}.{name}.password must contain at least 12 characters."
        )
    result = {"email": email}
    if password_required:
        result["password"] = password
    if token_required:
        token = str(value.get("token") or "")
        if len(token) < 32:
            raise CommandError(
                f"{SEED_ENV}.{name}.token must contain at least 32 characters."
            )
        result["token"] = token
    return result


def _seed_config():
    payload = _load_json_env(SEED_ENV)
    missing = sorted(set(REQUIRED_IDENTITIES) - set(payload))
    unexpected = sorted(set(payload) - set(REQUIRED_IDENTITIES))
    if missing or unexpected:
        details = []
        if missing:
            details.append(f"missing: {', '.join(missing)}")
        if unexpected:
            details.append(f"unexpected: {', '.join(unexpected)}")
        raise CommandError(f"Invalid {SEED_ENV} keys ({'; '.join(details)}).")
    return {
        name: _validate_identity(
            name,
            payload[name],
            password_required=name != "legacy_invitee",
            token_required=name in {"invitee", "legacy_invitee"},
        )
        for name in REQUIRED_IDENTITIES
    }


def _organization(*, slug, name):
    if slug not in INTEGRATION_ORG_SLUGS:
        raise CommandError("Refusing an organization outside integration slugs.")
    organization = Organization.objects.filter(slug=slug).first()
    if organization is None:
        organization = Organization(slug=slug, name=name)
    elif organization.name != name:
        raise CommandError(
            f"Organization slug {slug!r} exists without its integration label."
        )
    organization.name = name
    organization.timezone_name = "UTC"
    organization.save()
    return organization


def _user(identity, *, first_name):
    user = User.objects.filter(email=identity["email"]).first()
    if user is None:
        user = User(email=identity["email"])
    elif user.first_name != first_name or user.last_name != USER_MARKER:
        raise CommandError(
            f"User {identity['email']!r} exists without integration markers."
        )
    user.first_name = first_name
    user.last_name = USER_MARKER
    user.email_verified_at = user.email_verified_at or timezone.now()
    user.is_active = True
    user.is_staff = False
    user.is_superuser = False
    user.set_password(identity["password"])
    user.save()
    return user


def _membership(*, user, organization, role):
    if (
        user.last_name != USER_MARKER
        or user.email not in EXPECTED_EMAILS.values()
        or organization.slug not in INTEGRATION_ORG_SLUGS
    ):
        raise CommandError("Refusing to change an unlabeled membership.")
    existing = Membership.objects.filter(user=user).select_related(
        "organization"
    ).first()
    if existing and existing.organization_id != organization.pk:
        raise CommandError(
            "A labeled integration user already belongs to another organization."
        )
    membership, _ = Membership.objects.update_or_create(
        user=user,
        defaults={"organization": organization, "role": role},
    )
    return membership


def _foundation_record(
    model,
    *,
    organization,
    lookup,
    values,
    record_id=None,
    cost_code=False,
):
    if organization.slug not in INTEGRATION_ORG_SLUGS:
        raise CommandError("Refusing to change a record outside integration organizations.")
    labeled_code = lookup.get("code")
    if labeled_code is not None and not str(labeled_code).startswith("INT-CS-"):
        raise CommandError("Refusing to change an unlabeled foundation record.")
    if model is ProjectCostCode and not all(
        str(getattr(lookup.get(field_name), "code", "")).startswith("INT-CS-")
        for field_name in ("project", "phase", "cost_code")
    ):
        raise CommandError("Refusing to change an unlabeled project cost-code record.")
    instance = model.objects.for_org(organization).filter(**lookup).first()
    if instance is None:
        create_values = {
            "organization": organization,
            **lookup,
            **values,
        }
        if record_id is not None:
            create_values["id"] = record_id
        instance = model(**create_values)
    else:
        if record_id is not None and instance.pk != record_id:
            raise CommandError(
                f"{model.__name__} {lookup!r} exists with an unexpected id."
            )
        for field_name, field_value in values.items():
            setattr(instance, field_name, field_value)
    saver = save_cost_code_record if cost_code else save_foundation_record
    return saver(instance)


def _invitation(*, organization, invited_by, identity):
    if (
        organization.slug not in INTEGRATION_ORG_SLUGS
        or identity["email"] not in EXPECTED_EMAILS.values()
        or invited_by.last_name != USER_MARKER
    ):
        raise CommandError("Refusing to change an unlabeled invitation.")
    invitation = Invitation.objects.filter(
        organization=organization,
        email=identity["email"],
    ).order_by("created_at").first()
    if invitation is None:
        invitation = Invitation(
            organization=organization,
            email=identity["email"],
        )
    invitation.role = Membership.Role.VIEWER
    invitation.token_hash = invitation_token_hash(identity["token"])
    invitation.invited_by = invited_by
    invitation.expires_at = timezone.now() + timedelta(days=7)
    invitation.accepted_at = None
    invitation.revoked_at = None
    invitation.save()
    return invitation


class Command(BaseCommand):
    help = (
        "Seed guarded, labeled client-shell integration records in a local "
        "disposable PostgreSQL database."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--verify-owner-budget-amount",
            metavar="DECIMAL",
            help=(
                "Perform a read-only ORM verification of the seeded owner "
                "budget line instead of seeding."
            ),
        )

    def handle(self, *args, **options):
        database, host = _guard_database()
        _validate_product_override()
        expected_amount = options.get("verify_owner_budget_amount")
        if expected_amount is not None:
            self._verify_amount(
                database=database,
                host=host,
                raw_expected=expected_amount,
            )
            return

        config = _seed_config()
        with transaction.atomic():
            manifest = self._seed(config)
        self.stdout.write(json.dumps({
            "database": database,
            "host_type": "loopback",
            **manifest,
        }, sort_keys=True))

    def _seed(self, config):
        primary_org = _organization(
            slug=PRIMARY_ORG_SLUG,
            name="INT Client Shell Cost Control",
        )
        foreign_org = _organization(
            slug=FOREIGN_ORG_SLUG,
            name="INT Client Shell Foreign",
        )
        legacy_org = _organization(
            slug=LEGACY_ORG_SLUG,
            name="INT Client Shell Legacy",
        )

        owner = _user(config["owner"], first_name="Owner")
        viewer = _user(config["viewer"], first_name="Viewer")
        foreign_owner = _user(
            config["foreign_owner"],
            first_name="Foreign Owner",
        )
        legacy_owner = _user(
            config["legacy_owner"],
            first_name="Legacy Owner",
        )
        invitee = _user(config["invitee"], first_name="Invitee")

        _membership(
            user=owner,
            organization=primary_org,
            role=Membership.Role.OWNER,
        )
        _membership(
            user=viewer,
            organization=primary_org,
            role=Membership.Role.VIEWER,
        )
        _membership(
            user=foreign_owner,
            organization=foreign_org,
            role=Membership.Role.OWNER,
        )
        legacy_membership = _membership(
            user=legacy_owner,
            organization=legacy_org,
            role=Membership.Role.OWNER,
        )

        invitee_membership = Membership.objects.filter(user=invitee).select_related(
            "organization"
        ).first()
        removed_invitee_membership_count = 0
        if invitee_membership:
            if invitee_membership.organization_id != primary_org.pk:
                raise CommandError(
                    "The labeled invitation user belongs to an unexpected organization."
                )
            invitee_membership.delete()
            removed_invitee_membership_count = 1

        entity = _foundation_record(
            Entity,
            organization=primary_org,
            lookup={"code": ENTITY_CODE},
            values={
                "legal_name": "INT Client Shell Development LLC",
                "display_name": "INT Client Shell Entity",
                "entity_type": "LLC",
                "status": Entity.Status.ACTIVE,
                "external_id": "",
                "notes": "Labeled disposable integration record.",
            },
        )
        project = _foundation_record(
            Project,
            organization=primary_org,
            lookup={"code": PROJECT_CODE},
            values={
                "entity": entity,
                "name": "INT Client Shell Project",
                "description": "Labeled disposable integration project.",
                "project_type": "Ground-up development",
                "status": Project.Status.ACTIVE,
                "currency": "USD",
                "timezone": "America/Los_Angeles",
                "external_id": "",
            },
        )
        phase = _foundation_record(
            Phase,
            organization=primary_org,
            lookup={"project": project, "code": PHASE_CODE},
            values={
                "name": "INT Client Shell Phase",
                "description": "Labeled disposable integration phase.",
                "sort_order": 10,
                "status": Phase.Status.ACTIVE,
            },
        )
        assigned_code = _foundation_record(
            CostCode,
            organization=primary_org,
            lookup={"code": ASSIGNED_COST_CODE},
            values={
                "parent": None,
                "name": "INT Site Work",
                "description": "Assigned integration cost code.",
                "sort_order": 10,
                "is_active": True,
                "external_id": "",
            },
            cost_code=True,
        )
        _foundation_record(
            CostCode,
            organization=primary_org,
            lookup={"code": UNASSIGNED_COST_CODE},
            values={
                "parent": None,
                "name": "INT General Conditions",
                "description": "Unassigned integration cost code.",
                "sort_order": 20,
                "is_active": True,
                "external_id": "",
            },
            cost_code=True,
        )
        assignment = _foundation_record(
            ProjectCostCode,
            organization=primary_org,
            lookup={
                "project": project,
                "phase": phase,
                "cost_code": assigned_code,
            },
            values={
                "project_alias": "INT Site Work",
                "description_override": "Editable draft integration row.",
                "sort_order": 10,
                "is_active": True,
            },
        )

        budget = ProjectBudget.objects.for_org(primary_org).filter(
            project=project,
            name=BUDGET_NAME,
        ).first()
        if budget is None:
            budget = create_budget(
                organization=primary_org,
                actor=owner,
                project=project,
                name=BUDGET_NAME,
                version_number=1,
                notes="Labeled disposable integration budget.",
            )
        elif budget.status != ProjectBudget.Status.DRAFT:
            raise CommandError("The labeled integration budget is no longer a draft.")

        labeled_lines = BudgetLine.objects.for_org(primary_org).filter(
            budget=budget,
            project_cost_code=assignment,
        )
        removed_line_count = labeled_lines.count()
        if removed_line_count:
            # The budget, assignment, and cost code are all deterministic
            # integration labels. Removing only their disposable lines keeps
            # the rehearsal repeatable while preserving restored baseline data.
            labeled_lines.delete()

        _foundation_record(
            Entity,
            organization=foreign_org,
            lookup={"code": FOREIGN_ENTITY_CODE},
            values={
                "legal_name": "INT Foreign Development LLC",
                "display_name": "INT Foreign Entity",
                "entity_type": "LLC",
                "status": Entity.Status.ACTIVE,
                "external_id": "",
                "notes": "Cross-organization integration sentinel.",
            },
            record_id=FOREIGN_ENTITY_ID,
        )

        legacy_opportunity, _ = Opportunity.objects.get_or_create(
            organization=legacy_org,
            code=LEGACY_OPPORTUNITY_CODE,
            defaults={
                "name": "INT Legacy Opportunity",
                "description": "Legacy-only product integration sentinel.",
                "status": Opportunity.Status.ACTIVE,
                "current_stage": 1,
                "created_by": legacy_owner,
                "owner": legacy_membership,
            },
        )
        legacy_opportunity.name = "INT Legacy Opportunity"
        legacy_opportunity.description = "Legacy-only product integration sentinel."
        legacy_opportunity.status = Opportunity.Status.ACTIVE
        legacy_opportunity.created_by = legacy_owner
        legacy_opportunity.owner = legacy_membership
        legacy_opportunity.save()
        Parcel.objects.update_or_create(
            opportunity=legacy_opportunity,
            defaults={
                "name": "INT Legacy Parcel",
                "address_line1": "100 Integration Way",
                "address_line2": "",
                "city": "Los Angeles",
                "state": "CA",
                "postal_code": "90001",
                "county": "Los Angeles",
                "parcel_number": "INT-CS-LEGACY-PARCEL",
                "country": "US",
                "lot_size_acres": Decimal("1.0000"),
                "asking_price": Decimal("100000.00"),
                "latitude": None,
                "longitude": None,
                "zoning_code": "",
                "notes": "Labeled disposable integration parcel.",
            },
        )

        _invitation(
            organization=primary_org,
            invited_by=owner,
            identity=config["invitee"],
        )
        _invitation(
            organization=legacy_org,
            invited_by=legacy_owner,
            identity=config["legacy_invitee"],
        )

        return {
            "seed": "INT-CLIENT-SHELL",
            "primary_organization_slug": PRIMARY_ORG_SLUG,
            "foreign_organization_slug": FOREIGN_ORG_SLUG,
            "legacy_organization_slug": LEGACY_ORG_SLUG,
            "project_code": PROJECT_CODE,
            "budget_name": BUDGET_NAME,
            "assigned_cost_code": ASSIGNED_COST_CODE,
            "foreign_entity_id": str(FOREIGN_ENTITY_ID),
            "preexisting_budget_lines_removed": removed_line_count,
            "accepted_invitee_memberships_removed": (
                removed_invitee_membership_count
            ),
            "budget_line_materialized": False,
        }

    def _verify_amount(self, *, database, host, raw_expected):
        try:
            expected = Decimal(str(raw_expected))
        except InvalidOperation as error:
            raise CommandError("Expected budget amount must be a decimal.") from error
        if not expected.is_finite() or expected.as_tuple().exponent < -2:
            raise CommandError("Expected budget amount must have at most two decimals.")

        line = BudgetLine.objects.for_org(
            Organization.objects.get(slug=PRIMARY_ORG_SLUG)
        ).select_related(
            "budget",
            "project_cost_code__cost_code",
        ).get(
            budget__name=BUDGET_NAME,
            project_cost_code__cost_code__code=ASSIGNED_COST_CODE,
        )
        value = line.original_amount
        if not isinstance(value, Decimal):
            raise CommandError("Django did not return the budget amount as Decimal.")
        if value != expected:
            raise CommandError(
                f"Expected {expected:.2f}; PostgreSQL returned {value:.2f}."
            )
        self.stdout.write(json.dumps({
            "database": database,
            "host_type": "loopback" if _is_loopback_host(host) else "nonlocal",
            "database_vendor": connection.vendor,
            "django_python_type": type(value).__name__,
            "original_amount": f"{value:.2f}",
            "verified": True,
        }, sort_keys=True))
