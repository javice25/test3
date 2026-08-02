from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.ai_services import AIAnalysisConflict, create_ai_analysis
from core.models import Organization


class DeploymentHealthTests(TestCase):
    def test_liveness_is_public_and_sanitized(self):
        response = self.client.get(reverse("healthz"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_readiness_checks_the_database_without_exposing_details(self):
        response = self.client.get(reverse("readyz"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready"})

    @patch("config.views.connection.cursor", side_effect=DatabaseError)
    def test_readiness_returns_sanitized_failure(self, _cursor):
        response = self.client.get(reverse("readyz"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})

    def test_robots_disallows_indexing(self):
        response = self.client.get(reverse("robots-txt"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"User-agent: *\nDisallow: /\n")


class StagingAccessSafetyTests(TestCase):
    @override_settings(ACCOUNT_REGISTRATION_ENABLED=False)
    def test_account_registration_can_be_disabled(self):
        response = self.client.post(
            reverse("register"),
            data={
                "email": "staging-new-user@example.test",
                "first_name": "STAGING",
                "last_name": "SAMPLE",
                "password": "a-valid-looking-review-password",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            get_user_model().objects.filter(
                email="staging-new-user@example.test"
            ).exists()
        )

    @override_settings(PASSWORD_RECOVERY_ENABLED=False)
    def test_password_recovery_can_be_disabled(self):
        forgot = self.client.post(
            reverse("forgot-password"),
            data={"email": "staging-review@example.test"},
            content_type="application/json",
        )
        reset = self.client.post(
            reverse("reset-password"),
            data={"token": "not-a-token", "password": "not-a-password"},
            content_type="application/json",
        )

        self.assertEqual(forgot.status_code, 403)
        self.assertEqual(reset.status_code, 403)

    @override_settings(ORGANIZATION_CREATION_ENABLED=False)
    def test_workspace_creation_can_be_disabled(self):
        user = get_user_model().objects.create_user(
            email="staging-review@example.test",
            password="a-valid-looking-review-password",
            email_verified_at=timezone.now(),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse("organization"),
            data={"name": "STAGING SAMPLE Workspace"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Organization.objects.exists())


class DisabledAIAnalysisTests(SimpleTestCase):
    @override_settings(AI_ANALYSIS_ENABLED=False)
    def test_disabled_ai_fails_before_creating_or_calling_a_provider(self):
        with self.assertRaises(AIAnalysisConflict) as raised:
            create_ai_analysis(
                opportunity=None,
                actor=None,
                idempotency_key="staging-disabled",
            )

        self.assertEqual(raised.exception.code, "ai_analysis_disabled")
