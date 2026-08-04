import re
from urllib.parse import unquote

from django.conf import settings
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.models import User

from .helpers import PASSWORD, verified_user


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="http://localhost:5173",
)
class AuthenticationTests(APITestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def csrf(self):
        response = self.client.get(reverse("csrf"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("csrftoken", response.cookies)
        return response.data["csrfToken"]

    def post_with_csrf(self, url, data):
        token = self.csrf()
        return self.client.post(
            url,
            data,
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )

    def email_token(self):
        match = re.search(r"token=([^\s]+)", mail.outbox[-1].body)
        self.assertIsNotNone(match)
        return unquote(match.group(1))

    def test_state_changing_anonymous_auth_endpoints_require_csrf(self):
        response = self.client.post(
            reverse("register"),
            {"email": "owner@example.com", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["status"], status.HTTP_403_FORBIDDEN)
        self.assertFalse(User.objects.exists())

    def test_registration_verification_login_session_and_logout(self):
        response = self.post_with_csrf(
            reverse("register"),
            {
                "email": "Owner@Example.com",
                "password": PASSWORD,
                "first_name": "Morgan",
                "last_name": "Lee",
            },
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get()
        self.assertEqual(user.email, "owner@example.com")
        self.assertIsNone(user.email_verified_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[-1].subject, "Verify your BuildSight email")
        self.assertNotIn("BuildSight AI", mail.outbox[-1].body)

        login_response = self.post_with_csrf(
            reverse("login"),
            {"email": user.email, "password": PASSWORD},
        )
        self.assertEqual(login_response.status_code, status.HTTP_403_FORBIDDEN)

        verification = self.post_with_csrf(
            reverse("verify-email"),
            {"token": self.email_token()},
        )
        self.assertEqual(verification.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertIsNotNone(user.email_verified_at)

        login_response = self.post_with_csrf(
            reverse("login"),
            {"email": "OWNER@example.com", "password": PASSWORD},
        )
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        self.assertTrue(login_response.data["authenticated"])
        self.assertIsNone(login_response.data["organization"])

        session = self.client.get(reverse("session"))
        self.assertEqual(session.status_code, status.HTTP_200_OK)
        self.assertTrue(session.data["authenticated"])
        self.assertEqual(session.data["user"]["email"], "owner@example.com")

        missing_csrf = self.client.post(reverse("logout"), {}, format="json")
        self.assertEqual(missing_csrf.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(self.client.get(reverse("session")).data["authenticated"])

        logout_response = self.post_with_csrf(reverse("logout"), {})
        self.assertEqual(logout_response.status_code, status.HTTP_200_OK)
        self.assertFalse(self.client.get(reverse("session")).data["authenticated"])

    def test_duplicate_registration_is_case_insensitive(self):
        verified_user("person@example.com")
        response = self.post_with_csrf(
            reverse("register"),
            {"email": "PERSON@EXAMPLE.COM", "password": PASSWORD},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    def test_resend_and_password_reset_are_non_enumerating(self):
        user = verified_user("verified@example.com")
        unknown = self.post_with_csrf(
            reverse("forgot-password"), {"email": "missing@example.com"}
        )
        self.assertEqual(unknown.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

        response = self.post_with_csrf(
            reverse("forgot-password"), {"email": user.email}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[-1].subject, "Reset your BuildSight password")
        self.assertNotIn("BuildSight AI", mail.outbox[-1].body)
        reset_token = self.email_token()

        new_password = "A-Different-Secure-Password-739!"
        reset = self.post_with_csrf(
            reverse("reset-password"),
            {"token": reset_token, "password": new_password},
        )
        self.assertEqual(reset.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))

        replay = self.post_with_csrf(
            reverse("reset-password"),
            {"token": reset_token, "password": PASSWORD},
        )
        self.assertEqual(replay.status_code, status.HTTP_400_BAD_REQUEST)

    def test_anonymous_session_is_a_safe_200_response(self):
        response = self.client.get(reverse("session"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            {
                "authenticated": False,
                "ai_analysis_enabled": settings.AI_ANALYSIS_ENABLED,
            },
        )
