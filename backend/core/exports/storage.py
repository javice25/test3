from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from core.documents.storage import (
    DocumentStorageError as ExportStorageError,
    DocumentStorageNotFound as ExportStorageNotFound,
    LocalPrivateStorageAdapter,
    PrivateStorageAdapter,
)


class LocalExportStorageAdapter(LocalPrivateStorageAdapter):
    def __init__(self):
        super().__init__(root=settings.EXPORT_LOCAL_STORAGE_ROOT)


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
