import re
from urllib.parse import unquote

from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.models import Invitation, Membership, User

from .helpers import PASSWORD, verified_user, workspace_for


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="http://localhost:5173",
)
class WorkspaceTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("owner@example.com")
        self.client.force_authenticate(self.owner)

    def test_verified_user_creates_exactly_one_workspace_as_owner(self):
        response = self.client.post(
            reverse("organization"), {"name": "Northstar Development"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        membership = Membership.objects.get(user=self.owner)
        self.assertEqual(membership.role, Membership.Role.OWNER)
        self.assertEqual(membership.organization.name, "Northstar Development")
        self.assertEqual(
            membership.organization.audit_events.get().event_type,
            "organization.created",
        )

        duplicate = self.client.post(
            reverse("organization"), {"name": "Second Company"}, format="json"
        )
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unverified_authenticated_user_cannot_create_workspace(self):
        unverified = User.objects.create_user(
            email="unverified@example.com", password=PASSWORD
        )
        self.client.force_authenticate(unverified)
        response = self.client.post(
            reverse("organization"), {"name": "Unverified LLC"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_owner_invites_and_matching_verified_user_accepts(self):
        organization = workspace_for(self.owner, "Northstar Development")
        response = self.client.post(
            reverse("invitation-list"),
            {"email": "teammate@example.com", "role": Membership.Role.TEAM_MEMBER},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("token", response.data)
        self.assertEqual(len(mail.outbox), 1)
        raw_token = unquote(
            re.search(r"token=([^\s]+)", mail.outbox[-1].body).group(1)
        )

        teammate = verified_user("teammate@example.com")
        self.client.force_authenticate(teammate)
        accepted = self.client.post(
            reverse("invitation-accept"), {"token": raw_token}, format="json"
        )
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        membership = Membership.objects.get(user=teammate)
        self.assertEqual(membership.organization, organization)
        self.assertEqual(membership.role, Membership.Role.TEAM_MEMBER)
        self.assertEqual(
            Invitation.objects.get().status,
            "accepted",
        )

    def test_wrong_email_cannot_accept_invitation(self):
        workspace_for(self.owner, "Northstar Development")
        self.client.post(
            reverse("invitation-list"),
            {"email": "expected@example.com", "role": Membership.Role.VIEWER},
            format="json",
        )
        raw_token = unquote(
            re.search(r"token=([^\s]+)", mail.outbox[-1].body).group(1)
        )
        wrong_user = verified_user("wrong@example.com")
        self.client.force_authenticate(wrong_user)
        response = self.client.post(
            reverse("invitation-accept"), {"token": raw_token}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Membership.objects.filter(user=wrong_user).exists())

    def test_viewer_cannot_invite_or_change_membership(self):
        organization = workspace_for(self.owner, "Northstar Development")
        viewer = verified_user("viewer@example.com")
        viewer_membership = Membership.objects.create(
            organization=organization,
            user=viewer,
            role=Membership.Role.VIEWER,
        )
        self.client.force_authenticate(viewer)
        invite = self.client.post(
            reverse("invitation-list"),
            {"email": "new@example.com", "role": Membership.Role.VIEWER},
            format="json",
        )
        self.assertEqual(invite.status_code, status.HTTP_403_FORBIDDEN)
        role_change = self.client.patch(
            reverse("membership-detail", args=[viewer_membership.pk]),
            {"role": Membership.Role.TEAM_MEMBER},
            format="json",
        )
        self.assertEqual(role_change.status_code, status.HTTP_403_FORBIDDEN)

    def test_expired_invitation_can_be_replaced(self):
        organization = workspace_for(self.owner, "Northstar Development")
        Invitation.objects.create(
            organization=organization,
            email="late@example.com",
            role=Membership.Role.VIEWER,
            token_hash="a" * 64,
            invited_by=self.owner,
            expires_at=timezone.now() - timezone.timedelta(minutes=1),
        )
        response = self.client.post(
            reverse("invitation-list"),
            {"email": "late@example.com", "role": Membership.Role.VIEWER},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            Invitation.objects.filter(email="late@example.com").count(),
            2,
        )
        self.assertEqual(
            Invitation.objects.filter(
                email="late@example.com", revoked_at__isnull=False
            ).count(),
            1,
        )
