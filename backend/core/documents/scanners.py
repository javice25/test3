from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.conf import settings


class MalwareScannerError(Exception):
    def __init__(self, code, safe_message):
        self.code = code
        self.safe_message = safe_message
        super().__init__(safe_message)


class RetryableMalwareScannerError(MalwareScannerError):
    pass


class NonRetryableMalwareScannerError(MalwareScannerError):
    pass


@dataclass(frozen=True)
class MalwareScanResult:
    infected: bool
    provider: str
    version: str


class MalwareScanner(ABC):
    @abstractmethod
    def scan(self, content):
        raise NotImplementedError


class DeterministicFakeMalwareScanner(MalwareScanner):
    provider = "deterministic_fake"
    version = "1"

    def scan(self, content):
        marker = settings.DOCUMENT_FAKE_SCANNER_INFECTED_MARKER.encode(
            "utf-8"
        )
        return MalwareScanResult(
            infected=marker in content,
            provider=self.provider,
            version=self.version,
        )
