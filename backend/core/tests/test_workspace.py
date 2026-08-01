import re
from urllib.parse import unquote

from django.contrib.auth import authenticate
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from core.models import Invitation, Membership, User
from core.services import invitation_token_hash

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
        self.assertEqual(
            mail.outbox[-1].subject,
            "Join Northstar Development on BuildSight",
        )
        self.assertNotIn("BuildSight AI", mail.outbox[-1].body)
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

    def test_owner_resends_invitation_with_rotated_token_and_expiry(self):
        organization = workspace_for(self.owner, "Northstar Development")
        created = self.client.post(
            reverse("invitation-list"),
            {"email": "resend@example.com", "role": Membership.Role.VIEWER},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        invitation = Invitation.objects.get(pk=created.data["id"])
        original_hash = invitation.token_hash
        original_expiry = invitation.expires_at
        original_token = unquote(
            re.search(r"token=([^\s]+)", mail.outbox[-1].body).group(1)
        )

        resent = self.client.post(
            reverse("invitation-resend", args=[invitation.pk]),
            {},
            format="json",
        )
        self.assertEqual(resent.status_code, status.HTTP_200_OK)
        invitation.refresh_from_db()
        self.assertNotEqual(invitation.token_hash, original_hash)
        self.assertGreater(invitation.expires_at, original_expiry)
        self.assertEqual(invitation.status, "pending")
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(
            organization.audit_events.filter(
                event_type="invitation.resent"
            ).count(),
            1,
        )

        invited_user = verified_user("resend@example.com")
        self.client.force_authenticate(invited_user)
        old_token_response = self.client.post(
            reverse("invitation-accept"),
            {"token": original_token},
            format="json",
        )
        self.assertEqual(old_token_response.status_code, status.HTTP_404_NOT_FOUND)
        new_token = unquote(
            re.search(r"token=([^\s]+)", mail.outbox[-1].body).group(1)
        )
        accepted = self.client.post(
            reverse("invitation-accept"),
            {"token": new_token},
            format="json",
        )
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)

        replay = self.client.post(
            reverse("invitation-accept"),
            {"token": new_token},
            format="json",
        )
        self.assertEqual(replay.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already been used", str(replay.data["token"]))

        self.client.force_authenticate(self.owner)
        accepted_resend = self.client.post(
            reverse("invitation-resend", args=[invitation.pk]),
            {},
            format="json",
        )
        self.assertEqual(accepted_resend.status_code, status.HTTP_400_BAD_REQUEST)

    def test_accept_invitation_distinguishes_expired_and_revoked_tokens(self):
        organization = workspace_for(self.owner, "Northstar Development")
        cases = (
            (
                "expired@example.com",
                "expired-token",
                timezone.now() - timezone.timedelta(minutes=1),
                None,
                "has expired",
            ),
            (
                "revoked@example.com",
                "revoked-token",
                timezone.now() + timezone.timedelta(days=1),
                timezone.now(),
                "has been revoked",
            ),
        )
        for email, raw_token, expires_at, revoked_at, expected in cases:
            with self.subTest(email=email):
                Invitation.objects.create(
                    organization=organization,
                    email=email,
                    role=Membership.Role.VIEWER,
                    token_hash=invitation_token_hash(raw_token),
                    invited_by=self.owner,
                    expires_at=expires_at,
                    revoked_at=revoked_at,
                )
                invited_user = verified_user(email)
                self.client.force_authenticate(invited_user)
                response = self.client.post(
                    reverse("invitation-accept"),
                    {"token": raw_token},
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn(expected, str(response.data["token"]))

    def test_owner_deactivates_member_without_deleting_membership_history(self):
        organization = workspace_for(self.owner, "Northstar Development")
        member = verified_user("member@example.com")
        membership = Membership.objects.create(
            organization=organization,
            user=member,
            role=Membership.Role.TEAM_MEMBER,
        )

        membership_count = Membership.objects.count()
        unsupported_create = self.client.post(
            reverse("membership-list"),
            {"role": Membership.Role.VIEWER},
            format="json",
        )
        self.assertEqual(
            unsupported_create.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(Membership.objects.count(), membership_count)

        removed = self.client.delete(
            reverse("membership-detail", args=[membership.pk])
        )
        self.assertEqual(removed.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        deactivated = self.client.post(
            reverse("membership-deactivate", args=[membership.pk]),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertFalse(deactivated.data["is_active"])
        member.refresh_from_db()
        self.assertFalse(member.is_active)
        self.assertTrue(Membership.objects.filter(pk=membership.pk).exists())
        self.assertIsNone(
            authenticate(email=member.email, password=PASSWORD)
        )
        self.assertEqual(
            organization.audit_events.filter(
                event_type="membership.deactivated",
                object_id=str(membership.pk),
            ).count(),
            1,
        )

        repeated = self.client.post(
            reverse("membership-deactivate", args=[membership.pk]),
            {},
            format="json",
        )
        self.assertEqual(repeated.status_code, status.HTTP_200_OK)
        self.assertEqual(
            organization.audit_events.filter(
                event_type="membership.deactivated",
                object_id=str(membership.pk),
            ).count(),
            1,
        )

    def test_member_deactivation_blocks_owner_self_and_non_owner(self):
        organization = workspace_for(self.owner, "Northstar Development")
        viewer = verified_user("viewer@example.com")
        viewer_membership = Membership.objects.create(
            organization=organization,
            user=viewer,
            role=Membership.Role.VIEWER,
        )
        owner_membership = self.owner.membership

        self_deactivation = self.client.post(
            reverse("membership-deactivate", args=[owner_membership.pk]),
            {},
            format="json",
        )
        self.assertEqual(
            self_deactivation.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_active)

        self.client.force_authenticate(viewer)
        unauthorized = self.client.post(
            reverse("membership-deactivate", args=[owner_membership.pk]),
            {},
            format="json",
        )
        self.assertEqual(unauthorized.status_code, status.HTTP_403_FORBIDDEN)
        viewer.refresh_from_db()
        self.assertTrue(viewer.is_active)
        self.assertTrue(Membership.objects.filter(pk=viewer_membership.pk).exists())
