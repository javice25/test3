import json
import os
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from core.management.commands import seed_staging_review as seed
from core.models import AuditEvent, Membership, Organization, User
from cost_control.models import (
    BudgetLine,
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectBudget,
    ProjectCostCode,
)


REVIEW_EMAIL = "staging-review-account@example.test"
REVIEW_PASSWORD = "Staging-review-only-4387!"


def command_environment(**overrides):
    values = {
        seed.ALLOW_ENV: "true",
        seed.EMAIL_ENV: REVIEW_EMAIL,
        seed.PASSWORD_ENV: REVIEW_PASSWORD,
        **overrides,
    }
    return patch.dict(os.environ, values, clear=False)


@override_settings(
    BUILDSIGHT_STAGING=True,
    BUILDSIGHT_ALLOW_STAGING_COMMANDS_ON_TEST_DATABASE=False,
)
class StagingReviewGuardTests(SimpleTestCase):
    def test_requires_staging_setting(self):
        with (
            override_settings(BUILDSIGHT_STAGING=False),
            command_environment(),
            self.assertRaisesMessage(CommandError, "BUILDSIGHT_STAGING=True"),
        ):
            seed.guard_staging_database()

    def test_requires_explicit_process_opt_in(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(seed.ALLOW_ENV, None)
            with self.assertRaisesMessage(CommandError, seed.ALLOW_ENV):
                seed.guard_staging_database()

    def test_requires_postgresql(self):
        fake_connection = SimpleNamespace(
            vendor="sqlite",
            settings_dict={"NAME": "buildsight_staging", "HOST": "db.internal"},
        )
        with (
            command_environment(),
            patch.object(seed, "connection", fake_connection),
            self.assertRaisesMessage(CommandError, "require PostgreSQL"),
        ):
            seed.guard_staging_database()

    def test_requires_staging_database_name(self):
        fake_connection = SimpleNamespace(
            vendor="postgresql",
            settings_dict={"NAME": "buildsight", "HOST": "db.internal"},
        )
        with (
            command_environment(),
            patch.object(seed, "connection", fake_connection),
            self.assertRaisesMessage(CommandError, "must contain the word 'staging'"),
        ):
            seed.guard_staging_database()

    def test_rejects_loopback_database_host(self):
        fake_connection = SimpleNamespace(
            vendor="postgresql",
            settings_dict={
                "NAME": "buildsight_staging",
                "HOST": "127.0.0.1",
            },
        )
        with (
            command_environment(),
            patch.object(seed, "connection", fake_connection),
            self.assertRaisesMessage(CommandError, "non-loopback"),
        ):
            seed.guard_staging_database()


@override_settings(
    BUILDSIGHT_STAGING=True,
    BUILDSIGHT_ALLOW_STAGING_COMMANDS_ON_TEST_DATABASE=True,
)
class StagingReviewCommandTests(TestCase):
    def run_seed(self):
        stdout = StringIO()
        with command_environment():
            call_command("seed_staging_review", stdout=stdout)
        return json.loads(stdout.getvalue())

    def run_cleanup(self):
        stdout = StringIO()
        with command_environment():
            call_command(
                "cleanup_staging_review",
                confirm_staging_sample=True,
                stdout=stdout,
            )
        return json.loads(stdout.getvalue())

    def test_seed_creates_complete_labeled_review_dataset(self):
        manifest = self.run_seed()

        organization = Organization.objects.get(slug=seed.ORGANIZATION_SLUG)
        user = User.objects.get(email=REVIEW_EMAIL)
        membership = Membership.objects.get(user=user, organization=organization)
        entity = Entity.objects.for_org(organization).get(code=seed.ENTITY_CODE)
        project = Project.objects.for_org(organization).get(
            code=seed.PROJECT_CODE
        )
        phase = Phase.objects.for_org(organization).get(code=seed.PHASE_CODE)
        budget = ProjectBudget.objects.for_org(organization).get(
            project=project,
            version_number=1,
        )
        lines = BudgetLine.objects.for_org(organization).filter(budget=budget)

        self.assertEqual(organization.name, seed.ORGANIZATION_NAME)
        self.assertEqual(user.first_name, seed.REVIEW_FIRST_NAME)
        self.assertEqual(user.last_name, seed.REVIEW_LAST_NAME)
        self.assertTrue(user.email_verified_at)
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(membership.role, Membership.Role.OWNER)
        self.assertTrue(user.check_password(REVIEW_PASSWORD))
        self.assertEqual(entity.projects.count(), 1)
        self.assertEqual(project.entity, entity)
        self.assertEqual(phase.project, project)
        self.assertEqual(
            CostCode.objects.for_org(organization).count(),
            len(seed.COST_CODE_SPECS),
        )
        self.assertEqual(
            ProjectCostCode.objects.for_org(organization).count(),
            len(seed.COST_CODE_SPECS),
        )
        self.assertEqual(budget.name, seed.BUDGET_NAME)
        self.assertEqual(budget.status, ProjectBudget.Status.DRAFT)
        self.assertEqual(lines.count(), len(seed.COST_CODE_SPECS))
        self.assertEqual(
            sum(
                lines.values_list("original_amount", flat=True),
                Decimal("0.00"),
            ),
            Decimal("1940000.00"),
        )
        self.assertEqual(manifest["dataset"], seed.DATASET)
        self.assertEqual(manifest["budget_original_total"], "1940000.00")
        self.assertNotIn(REVIEW_PASSWORD, json.dumps(manifest))

    def test_seed_is_idempotent_and_resets_safe_review_values(self):
        self.run_seed()
        organization = Organization.objects.get(slug=seed.ORGANIZATION_SLUG)
        line = BudgetLine.objects.for_org(organization).order_by("sort_order").first()
        line.original_amount = Decimal("1.00")
        line.save()

        first_counts = {
            "organizations": Organization.objects.count(),
            "users": User.objects.count(),
            "entities": Entity.objects.count(),
            "projects": Project.objects.count(),
            "phases": Phase.objects.count(),
            "cost_codes": CostCode.objects.count(),
            "assignments": ProjectCostCode.objects.count(),
            "budgets": ProjectBudget.objects.count(),
            "lines": BudgetLine.objects.count(),
        }
        self.run_seed()

        self.assertEqual(
            first_counts,
            {
                "organizations": Organization.objects.count(),
                "users": User.objects.count(),
                "entities": Entity.objects.count(),
                "projects": Project.objects.count(),
                "phases": Phase.objects.count(),
                "cost_codes": CostCode.objects.count(),
                "assignments": ProjectCostCode.objects.count(),
                "budgets": ProjectBudget.objects.count(),
                "lines": BudgetLine.objects.count(),
            },
        )
        line.refresh_from_db()
        self.assertEqual(
            line.original_amount,
            seed.COST_CODE_SPECS[0]["original_amount"],
        )

    def test_seed_refuses_unlabeled_reserved_organization(self):
        organization = Organization.objects.create(
            slug=seed.ORGANIZATION_SLUG,
            name="Unrelated Organization",
            timezone_name="UTC",
        )

        with (
            command_environment(),
            self.assertRaisesMessage(CommandError, "unlabeled record"),
        ):
            call_command("seed_staging_review")

        organization.refresh_from_db()
        self.assertEqual(organization.name, "Unrelated Organization")
        self.assertFalse(User.objects.filter(email=REVIEW_EMAIL).exists())

    def test_seed_requires_credentials_without_exposing_password(self):
        with patch.dict(os.environ, {seed.ALLOW_ENV: "true"}, clear=False):
            os.environ.pop(seed.EMAIL_ENV, None)
            os.environ.pop(seed.PASSWORD_ENV, None)
            with self.assertRaisesMessage(CommandError, seed.EMAIL_ENV) as raised:
                call_command("seed_staging_review")
        self.assertNotIn(REVIEW_PASSWORD, str(raised.exception))

    def test_cleanup_removes_only_reserved_dataset_and_is_idempotent(self):
        unrelated_user = User.objects.create_user(
            email="unrelated@example.test",
            password="Unrelated-test-password-839!",
            first_name="Unrelated",
            last_name="User",
        )
        unrelated_organization = Organization.objects.create(
            slug="unrelated-workspace",
            name="Unrelated Workspace",
            timezone_name="UTC",
        )
        Membership.objects.create(
            organization=unrelated_organization,
            user=unrelated_user,
            role=Membership.Role.OWNER,
        )
        self.run_seed()

        result = self.run_cleanup()

        self.assertTrue(result["removed"])
        self.assertFalse(
            Organization.objects.filter(slug=seed.ORGANIZATION_SLUG).exists()
        )
        self.assertFalse(User.objects.filter(email=REVIEW_EMAIL).exists())
        self.assertTrue(
            Organization.objects.filter(pk=unrelated_organization.pk).exists()
        )
        self.assertTrue(User.objects.filter(pk=unrelated_user.pk).exists())
        self.assertFalse(
            AuditEvent._base_manager.filter(
                organization_id=unrelated_organization.pk
            ).exists()
        )

        second = self.run_cleanup()
        self.assertFalse(second["removed"])

    def test_cleanup_requires_one_shot_confirmation(self):
        self.run_seed()

        with (
            command_environment(),
            self.assertRaisesMessage(
                CommandError,
                "--confirm-staging-sample",
            ),
        ):
            call_command("cleanup_staging_review")

        self.assertTrue(
            Organization.objects.filter(slug=seed.ORGANIZATION_SLUG).exists()
        )

    def test_cleanup_refuses_unexpected_cost_control_data_atomically(self):
        self.run_seed()
        organization = Organization.objects.get(slug=seed.ORGANIZATION_SLUG)
        Entity.objects.create(
            organization=organization,
            code="STAGING-UNEXPECTED",
            legal_name="STAGING SAMPLE Unexpected Entity",
            display_name="STAGING SAMPLE Unexpected Entity",
            entity_type="STAGING SAMPLE Test",
            status=Entity.Status.ACTIVE,
            external_id="STAGING_SAMPLE_UNEXPECTED",
            notes="STAGING SAMPLE unexpected test record.",
        )
        original_line_count = BudgetLine.objects.for_org(organization).count()

        with (
            command_environment(),
            self.assertRaisesMessage(CommandError, "prevent cleanup"),
        ):
            call_command(
                "cleanup_staging_review",
                confirm_staging_sample=True,
            )

        self.assertTrue(
            Organization.objects.filter(pk=organization.pk).exists()
        )
        self.assertEqual(
            BudgetLine.objects.for_org(organization).count(),
            original_line_count,
        )
