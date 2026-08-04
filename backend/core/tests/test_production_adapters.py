"""Unit tests for the real (non-fake) production adapters.

These cover the adapters added for the production hosting rollout:
``S3PrivateStorageAdapter`` (exports/documents) and
``DjangoBackendEmailAdapter`` (real notification email). Both are exercised
without any real network access — boto3 calls are mocked, and email uses
Django's in-memory test backend.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core import mail
from django.test import TestCase, override_settings

from core.documents.storage import (
    DocumentStorageError,
    DocumentStorageNotFound,
    S3PrivateStorageAdapter,
)
from core.exports.storage import S3ExportStorageAdapter
from core.notifications.email import (
    DjangoBackendEmailAdapter,
    RetryableEmailAdapterError,
)


class S3PrivateStorageAdapterTests(TestCase):
    def test_raises_when_bucket_not_configured(self):
        with override_settings(DOCUMENT_S3_BUCKET=""):
            with self.assertRaises(DocumentStorageError):
                S3PrivateStorageAdapter()

    @override_settings(
        DOCUMENT_S3_BUCKET="test-bucket",
        DOCUMENT_S3_REGION="us-east-1",
        DOCUMENT_S3_ENDPOINT_URL="",
        DOCUMENT_S3_KEY_PREFIX="docs",
    )
    @patch("boto3.client")
    def test_save_open_cleanup_delegate_to_boto3_with_prefixed_key(
        self, mock_boto_client
    ):
        mock_client = MagicMock()
        mock_client.exceptions.NoSuchKey = type("NoSuchKey", (Exception,), {})
        mock_client.get_object.return_value = {
            "Body": SimpleNamespace(read=lambda: b"stored content"),
        }
        mock_boto_client.return_value = mock_client

        adapter = S3PrivateStorageAdapter()
        adapter.save("a/b/file.pdf", b"stored content")
        mock_client.put_object.assert_called_once_with(
            Bucket="test-bucket",
            Key="docs/a/b/file.pdf",
            Body=b"stored content",
            ServerSideEncryption="AES256",
        )

        with adapter.open("a/b/file.pdf") as stored:
            self.assertEqual(stored.read(), b"stored content")
        mock_client.get_object.assert_called_once_with(
            Bucket="test-bucket", Key="docs/a/b/file.pdf"
        )

        adapter.cleanup_unreferenced("a/b/file.pdf")
        mock_client.delete_object.assert_called_once_with(
            Bucket="test-bucket", Key="docs/a/b/file.pdf"
        )

    @override_settings(
        DOCUMENT_S3_BUCKET="test-bucket",
        DOCUMENT_S3_REGION="us-east-1",
        DOCUMENT_S3_ENDPOINT_URL="",
        DOCUMENT_S3_KEY_PREFIX="",
    )
    @patch("boto3.client")
    def test_open_raises_not_found_for_missing_key(self, mock_boto_client):
        mock_client = MagicMock()
        missing_key_error = type("NoSuchKey", (Exception,), {})
        mock_client.exceptions.NoSuchKey = missing_key_error
        mock_client.get_object.side_effect = missing_key_error()
        mock_boto_client.return_value = mock_client

        adapter = S3PrivateStorageAdapter()
        with self.assertRaises(DocumentStorageNotFound):
            adapter.open("missing.pdf")

    @override_settings(
        DOCUMENT_S3_BUCKET="test-bucket",
        DOCUMENT_S3_REGION="us-east-1",
        DOCUMENT_S3_ENDPOINT_URL="",
        DOCUMENT_S3_KEY_PREFIX="",
    )
    def test_rejects_path_traversal_keys(self):
        with patch("boto3.client"):
            adapter = S3PrivateStorageAdapter()
        for bad_key in ("../escape", "/absolute", "a/../../b", ""):
            with self.assertRaises(DocumentStorageError):
                adapter._key_for(bad_key)

    @override_settings(
        EXPORT_S3_BUCKET="export-bucket",
        EXPORT_S3_REGION="us-east-1",
        EXPORT_S3_ENDPOINT_URL="",
        EXPORT_S3_KEY_PREFIX="exports",
    )
    @patch("boto3.client")
    def test_export_adapter_reads_export_specific_settings(
        self, mock_boto_client
    ):
        mock_boto_client.return_value = MagicMock()
        adapter = S3ExportStorageAdapter()
        self.assertEqual(adapter._bucket, "export-bucket")
        self.assertEqual(adapter._key_for("report.pdf"), "exports/report.pdf")


def _fake_notification(*, title="Task due soon", message="Details.", email="dev@example.com"):
    return SimpleNamespace(
        pk="11111111-1111-4111-8111-111111111111",
        title=title,
        message=message,
        notification_type="task_due_soon",
        recipient=SimpleNamespace(email=email),
    )


class DjangoBackendEmailAdapterTests(TestCase):
    def test_sends_through_configured_email_backend(self):
        notification = _fake_notification()
        adapter = DjangoBackendEmailAdapter()

        result = adapter.send_notification(notification)

        self.assertEqual(result.status, "delivered")
        self.assertEqual(result.provider, "django-email-backend")
        self.assertTrue(result.reference)
        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, ["dev@example.com"])
        self.assertEqual(sent.subject, "Task due soon")
        self.assertEqual(sent.body, "Details.")

    @patch("core.notifications.email.EmailMessage.send")
    def test_wraps_delivery_failure_as_retryable(self, mock_send):
        mock_send.side_effect = OSError("smtp connection refused")
        notification = _fake_notification()
        adapter = DjangoBackendEmailAdapter()

        with self.assertRaises(RetryableEmailAdapterError):
            adapter.send_notification(notification)

    @patch("core.notifications.email.EmailMessage.send")
    def test_wraps_zero_sent_count_as_retryable(self, mock_send):
        mock_send.return_value = 0
        notification = _fake_notification()
        adapter = DjangoBackendEmailAdapter()

        with self.assertRaises(RetryableEmailAdapterError):
            adapter.send_notification(notification)
