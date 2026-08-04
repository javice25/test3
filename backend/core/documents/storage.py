import io
import os
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath

from django.conf import settings


class DocumentStorageError(Exception):
    pass


class DocumentStorageNotFound(DocumentStorageError):
    pass


class PrivateStorageAdapter(ABC):
    @abstractmethod
    def save(self, storage_key, content):
        raise NotImplementedError

    @abstractmethod
    def open(self, storage_key):
        raise NotImplementedError

    @abstractmethod
    def cleanup_unreferenced(self, storage_key):
        raise NotImplementedError


class LocalPrivateStorageAdapter(PrivateStorageAdapter):
    def __init__(self, root=None):
        self.root = Path(
            root or settings.DOCUMENT_LOCAL_STORAGE_ROOT
        ).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            self.root.chmod(0o700)
        except OSError:
            pass

    def _path_for(self, storage_key):
        key = PurePosixPath(str(storage_key))
        if (
            key.is_absolute()
            or not key.parts
            or any(part in {"", ".", ".."} for part in key.parts)
        ):
            raise DocumentStorageError("Invalid private storage key.")
        target = self.root.joinpath(*key.parts).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise DocumentStorageError(
                "Invalid private storage key."
            ) from exc
        return target

    def save(self, storage_key, content):
        target = self._path_for(storage_key)
        try:
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            private_directory = target.parent
            while private_directory != self.root.parent:
                try:
                    private_directory.chmod(0o700)
                except OSError:
                    pass
                if private_directory == self.root:
                    break
                private_directory = private_directory.parent
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            descriptor = os.open(target, flags, 0o600)
        except OSError:
            raise DocumentStorageError(
                "The private document object could not be stored."
            ) from None
        try:
            with os.fdopen(descriptor, "wb") as stored:
                stored.write(content)
                stored.flush()
        except OSError:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            raise DocumentStorageError(
                "The private document object could not be stored."
            ) from None
        try:
            target.chmod(0o600)
        except OSError:
            pass

    def open(self, storage_key):
        target = self._path_for(storage_key)
        try:
            return target.open("rb")
        except FileNotFoundError as exc:
            raise DocumentStorageNotFound(
                "The private document object was not found."
            ) from exc
        except OSError as exc:
            raise DocumentStorageError(
                "The private document object could not be opened."
            ) from exc

    def cleanup_unreferenced(self, storage_key):
        target = self._path_for(storage_key)
        try:
            target.unlink(missing_ok=True)
        except OSError as exc:
            raise DocumentStorageError(
                "The unreferenced private object could not be removed."
            ) from exc


class S3PrivateStorageAdapter(PrivateStorageAdapter):
    """Private object storage backed by S3 or an S3-compatible provider.

    Works with AWS S3 or any S3-compatible provider (e.g. Cloudflare R2,
    Backblaze B2) by setting an ``endpoint_url``. Subclasses supply which
    reserved ``*_S3_*`` settings to read (see
    ``core.exports.storage.S3ExportStorageAdapter``).
    """

    bucket_setting = "DOCUMENT_S3_BUCKET"
    region_setting = "DOCUMENT_S3_REGION"
    endpoint_setting = "DOCUMENT_S3_ENDPOINT_URL"
    key_prefix_setting = "DOCUMENT_S3_KEY_PREFIX"

    def __init__(self):
        import boto3
        from botocore.exceptions import BotoCoreError, ClientError

        self._client_errors = (BotoCoreError, ClientError)
        bucket = getattr(settings, self.bucket_setting, "")
        if not bucket:
            raise DocumentStorageError("Private object storage is not configured.")
        self._bucket = bucket
        prefix = getattr(settings, self.key_prefix_setting, "") or ""
        self._key_prefix = PurePosixPath(prefix) if prefix else None
        client_kwargs = {}
        region = getattr(settings, self.region_setting, "")
        if region:
            client_kwargs["region_name"] = region
        endpoint_url = getattr(settings, self.endpoint_setting, "")
        if endpoint_url:
            client_kwargs["endpoint_url"] = endpoint_url
        self._client = boto3.client("s3", **client_kwargs)

    def _key_for(self, storage_key):
        key = PurePosixPath(str(storage_key))
        if (
            key.is_absolute()
            or not key.parts
            or any(part in {"", ".", ".."} for part in key.parts)
        ):
            raise DocumentStorageError("Invalid private storage key.")
        if self._key_prefix is not None:
            key = self._key_prefix.joinpath(*key.parts)
        return str(key)

    def save(self, storage_key, content):
        try:
            self._client.put_object(
                Bucket=self._bucket,
                Key=self._key_for(storage_key),
                Body=content,
                ServerSideEncryption="AES256",
            )
        except self._client_errors as exc:
            raise DocumentStorageError(
                "The private object could not be stored."
            ) from exc

    def open(self, storage_key):
        try:
            response = self._client.get_object(
                Bucket=self._bucket,
                Key=self._key_for(storage_key),
            )
        except self._client.exceptions.NoSuchKey as exc:
            raise DocumentStorageNotFound(
                "The private object was not found."
            ) from exc
        except self._client_errors as exc:
            if _is_missing_key_error(exc):
                raise DocumentStorageNotFound(
                    "The private object was not found."
                ) from exc
            raise DocumentStorageError(
                "The private object could not be opened."
            ) from exc
        try:
            payload = response["Body"].read()
        except self._client_errors as exc:
            raise DocumentStorageError(
                "The private object could not be opened."
            ) from exc
        return io.BytesIO(payload)

    def cleanup_unreferenced(self, storage_key):
        try:
            self._client.delete_object(
                Bucket=self._bucket,
                Key=self._key_for(storage_key),
            )
        except self._client_errors as exc:
            raise DocumentStorageError(
                "The unreferenced private object could not be removed."
            ) from exc


def _is_missing_key_error(exc):
    response = getattr(exc, "response", None) or {}
    error = response.get("Error", {})
    code = str(error.get("Code", ""))
    return code in {"NoSuchKey", "404"}
