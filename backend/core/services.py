import hashlib
import secrets
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import AuditEvent

EMAIL_VERIFICATION_SALT = "buildsight.email-verification.v1"
PASSWORD_RESET_SALT = "buildsight.password-reset.v1"


def create_email_verification_token(user):
    return signing.dumps(
        {"user_id": str(user.pk), "email": user.email},
        salt=EMAIL_VERIFICATION_SALT,
        compress=True,
    )


def send_verification_email(user):
    token = create_email_verification_token(user)
    url = f"{settings.FRONTEND_URL}/verify-email?token={quote(token)}"
    send_mail(
        "Verify your BuildSight AI email",
        (
            "Verify your email address to activate your BuildSight AI account:\n\n"
            f"{url}\n\n"
            "If you did not create this account, you can ignore this message."
        ),
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )


def create_password_reset_token(user):
    payload = {
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user),
    }
    return signing.dumps(payload, salt=PASSWORD_RESET_SALT, compress=True)


def send_password_reset_email(user):
    token = create_password_reset_token(user)
    url = f"{settings.FRONTEND_URL}/reset-password?token={quote(token)}"
    send_mail(
        "Reset your BuildSight AI password",
        (
            "Use this link to reset your BuildSight AI password:\n\n"
            f"{url}\n\n"
            "If you did not request a reset, you can ignore this message."
        ),
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )


def new_invitation_token():
    raw_token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    return raw_token, digest


def invitation_token_hash(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def send_invitation_email(invitation, raw_token):
    url = f"{settings.FRONTEND_URL}/accept-invitation?token={quote(raw_token)}"
    send_mail(
        f"Join {invitation.organization.name} on BuildSight AI",
        (
            f"You were invited to join {invitation.organization.name} "
            f"as {invitation.get_role_display()}.\n\n"
            f"{url}\n\n"
            "This invitation expires in seven days."
        ),
        settings.DEFAULT_FROM_EMAIL,
        [invitation.email],
        fail_silently=False,
    )


def record_audit(
    *,
    organization,
    actor,
    event_type,
    target,
    description,
    metadata=None,
):
    normalized_metadata = dict(metadata or {})
    opportunity_id = getattr(target, "opportunity_id", None)
    if (
        not opportunity_id
        and target._meta.label_lower == "core.comment"
        and getattr(target, "task_id", None)
    ):
        opportunity_id = target.task.opportunity_id
    if opportunity_id and "opportunity_id" not in normalized_metadata:
        normalized_metadata["opportunity_id"] = str(opportunity_id)
    return AuditEvent.objects.create(
        organization=organization,
        actor=actor,
        event_type=event_type,
        object_type=target._meta.label_lower,
        object_id=str(target.pk),
        description=description,
        metadata=normalized_metadata,
    )
