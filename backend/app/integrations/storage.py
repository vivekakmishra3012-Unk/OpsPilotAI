"""Object storage abstraction (local disk for dev, seam for S3 / Cloudflare R2)."""

import uuid
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class ObjectStorageError(RuntimeError):
    """Raised on invalid storage keys or I/O failures."""


class ObjectStorageBackend(Protocol):
    def build_key(self, organization_id: uuid.UUID, file_ext: str) -> str: ...
    def put_bytes(self, key: str, data: bytes) -> None: ...
    def get_bytes(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class LocalObjectStorage:
    """Tenant-prefixed local disk storage with strict path traversal protection."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def build_key(self, organization_id: uuid.UUID, file_ext: str) -> str:
        safe_ext = file_ext.lower().lstrip(".").strip()
        if not safe_ext.isalnum():
            raise ObjectStorageError("Invalid file extension for storage key.")
        return f"orgs/{organization_id}/documents/{uuid.uuid4().hex}.{safe_ext}"

    def _resolve_safe_path(self, key: str) -> Path:
        if ".." in key or key.startswith("/") or "\\" in key:
            raise ObjectStorageError("Unsafe storage key rejected.")
        target = (self.root / key).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise ObjectStorageError("Storage path escapes configured root.") from exc
        return target

    def put_bytes(self, key: str, data: bytes) -> None:
        target = self._resolve_safe_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def get_bytes(self, key: str) -> bytes:
        target = self._resolve_safe_path(key)
        if not target.is_file():
            raise ObjectStorageError("Stored object not found.")
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve_safe_path(key)
        if target.is_file():
            target.unlink()


def get_storage_backend() -> ObjectStorageBackend:
    """Factory returning the configured storage backend."""
    settings = get_settings()
    return LocalObjectStorage(settings.local_storage_path)
