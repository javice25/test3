import hashlib
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import EmailMessage


@dataclass(frozen=True)
class EmailDeliveryResult:
    provider: str
    status: str
    reference: str


class EmailAdapterError(Exception):
    def __init__(self, code, safe_message):
        self.code = code
        self.safe_message = safe_message
        super().__init__(safe_message)


class RetryableEmailAdapterError(EmailAdapterError):
    pass


class NotificationEmailAdapter(ABC):
    @abstractmethod
    def send_notification(self, notification):
        raise NotImplementedError


class DeterministicFakeEmailAdapter(NotificationEmailAdapter):
    provider = "deterministic-fake"

    def send_notification(self, notification):
        identity = (
            f"{notification.pk}:{notification.recipient.email}:"
            f"{notification.notification_type}"
        )
        reference = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        return EmailDeliveryResult(
            provider=self.provider,
            status="simulated",
            reference=f"fake-{reference}",
        )


class DjangoBackendEmailAdapter(NotificationEmailAdapter):
    """Sends real notification email through Django's configured EMAIL_BACKEND.

    Works with any Django-supported backend (SMTP by default in production;
    an operator may point ``EMAIL_BACKEND`` at another Django-compatible
    backend without code changes here). Requires no additional third-party
    SDK beyond what a chosen transactional-email provider's SMTP endpoint
    needs.
    """

    provider = "django-email-backend"

    def send_notification(self, notification):
        reference = uuid.uuid4().hex
        message = EmailMessage(
            subject=notification.title,
            body=notification.message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[notification.recipient.email],
            headers={"X-BuildSight-Notification-Reference": reference},
        )
        try:
            sent_count = message.send(fail_silently=False)
        except (SMTPException, OSError, TimeoutError) as exc:
            raise RetryableEmailAdapterError(
                "email_delivery_failed",
                "The notification email could not be sent.",
            ) from exc
        if sent_count < 1:
            raise RetryableEmailAdapterError(
                "email_delivery_failed",
                "The notification email could not be sent.",
            )
        return EmailDeliveryResult(
            provider=self.provider,
            status="delivered",
            reference=reference,
        )
