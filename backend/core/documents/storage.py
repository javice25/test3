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
