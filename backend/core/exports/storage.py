from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from core.documents.storage import (
    DocumentStorageError as ExportStorageError,
    DocumentStorageNotFound as ExportStorageNotFound,
    LocalPrivateStorageAdapter,
    PrivateStorageAdapter,
    S3PrivateStorageAdapter,
)


class LocalExportStorageAdapter(LocalPrivateStorageAdapter):
    def __init__(self):
        super().__init__(root=settings.EXPORT_LOCAL_STORAGE_ROOT)


class S3ExportStorageAdapter(S3PrivateStorageAdapter):
    bucket_setting = "EXPORT_S3_BUCKET"
    region_setting = "EXPORT_S3_REGION"
    endpoint_setting = "EXPORT_S3_ENDPOINT_URL"
    key_prefix_setting = "EXPORT_S3_KEY_PREFIX"


def get_export_storage():
    try:
        adapter_class = import_string(settings.EXPORT_STORAGE_ADAPTER_CLASS)
        adapter = adapter_class()
    except (ImportError, TypeError, ValueError) as exc:
        raise ImproperlyConfigured(
            "The private export storage adapter is not configured."
        ) from exc
    if not isinstance(adapter, PrivateStorageAdapter):
        raise ImproperlyConfigured(
            "The private export storage adapter is invalid."
        )
    return adapter
