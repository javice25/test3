import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass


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
