import os
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management.base import CommandError
from django.urls import reverse
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from core.management.commands import seed_client_shell_integration as seed
from core.models import Opportunity, Organization, Parcel, User


class ClientShellSeedGuardTests(SimpleTestCase):
    def test_identity_must_use_the_exact_reserved_address(self):
        with self.assertRaisesMessage(
            CommandError,
            "must be 'int-client-shell-owner@example.test'",
        ):
            seed._validate_identity(
                "owner",
                {
                    "email": "owner@example.test",
                    "password": "long-enough-test-password",
                },
            )

    @override_settings(DEBUG=True)
    def test_original_nonprefix_database_name_is_refused(self):
        fake_connection = SimpleNamespace(
            vendor="postgresql",
            settings_dict={"NAME": "buildsight", "HOST": "127.0.0.1"},
        )
        with (
            patch.object(seed, "connection", fake_connection),
            patch.dict(os.environ, {seed.ALLOW_ENV: "1"}),
            self.assertRaisesMessage(
                CommandError,
                "Database name must start with",
            ),
        ):
            seed._guard_database()


class ClientShellSeedCollisionTests(TestCase):
    def test_unlabeled_preexisting_organization_is_refused(self):
        organization = Organization.objects.create(
            slug=seed.PRIMARY_ORG_SLUG,
            name="Unrelated customer organization",
            timezone_name="UTC",
        )

        with self.assertRaisesMessage(
            CommandError,
            "exists without its integration label",
        ):
            seed._organization(
                slug=seed.PRIMARY_ORG_SLUG,
                name="INT Client Shell Cost Control",
            )

        organization.refresh_from_db()
        self.assertEqual(organization.name, "Unrelated customer organization")

    def test_unlabeled_preexisting_reserved_user_is_refused(self):
        user = User.objects.create_user(
            email=seed.EXPECTED_EMAILS["owner"],
            password="original-local-test-password",
            first_name="Unrelated",
            last_name="Customer",
        )

        with self.assertRaisesMessage(
            CommandError,
            "exists without integration markers",
        ):
            seed._user(
                {
                    "email": seed.EXPECTED_EMAILS["owner"],
                    "password": "replacement-local-test-password",
                },
                first_name="Owner",
            )

        user.refresh_from_db()
        self.assertEqual(user.first_name, "Unrelated")
        self.assertEqual(user.last_name, "Customer")
        self.assertTrue(user.check_password("original-local-test-password"))


@override_settings(
    BUILDSIGHT_PRODUCT_MODE_OVERRIDES={
        f"slug:{seed.LEGACY_ORG_SLUG}": "LEGACY_OPPORTUNITIES",
    },
)
class ClientShellSeedLegacyOpportunityTests(TestCase):
    def test_seeded_legacy_opportunity_is_complete_and_listable(self):
        config = {
            name: {
                "email": email,
                **(
                    {}
                    if name == "legacy_invitee"
                    else {"password": f"integration-{name}-password"}
                ),
                **(
                    {"token": f"integration-{name}-token-" + ("x" * 32)}
                    if name in {"invitee", "legacy_invitee"}
                    else {}
                ),
            }
            for name, email in seed.EXPECTED_EMAILS.items()
        }

        seed.Command()._seed(config)

        opportunity = Opportunity.objects.get(
            organization__slug=seed.LEGACY_ORG_SLUG,
            code=seed.LEGACY_OPPORTUNITY_CODE,
        )
        self.assertTrue(Parcel.objects.filter(opportunity=opportunity).exists())

        client = APIClient()
        client.force_authenticate(opportunity.created_by)
        response = client.get(reverse("opportunity-list"))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], str(opportunity.pk))
        self.assertEqual(
            response.data[0]["parcel"]["parcel_number"],
            "INT-CS-LEGACY-PARCEL",
        )
