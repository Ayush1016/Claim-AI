from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import get_settings


class StorageBackend(ABC):
    """Abstract document storage backend."""

    @abstractmethod
    def save(self, key: str, data: bytes) -> str:
        """Persist bytes under storage key and return resolved key."""

    @abstractmethod
    def read(self, key: str) -> bytes:
        """Read bytes for storage key."""

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete object at storage key."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Check whether storage key exists."""

    @abstractmethod
    def local_path(self, key: str) -> Path | None:
        """Return local filesystem path if supported, else None."""


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage with strict path-traversal protection."""

    def __init__(self, base_dir: str | None = None):
        settings = get_settings()
        self.base_dir = Path(base_dir or settings.storage_path).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, key: str) -> Path:
        clean_key = key.lstrip("/\\")
        target = (self.base_dir / clean_key).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise ValueError("Invalid storage key: path traversal detected")
        return target

    def save(self, key: str, data: bytes) -> str:
        target = self._safe_resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def read(self, key: str) -> bytes:
        target = self._safe_resolve(key)
        if not target.exists():
            raise FileNotFoundError(f"Document not found: {key}")
        return target.read_bytes()

    def delete(self, key: str) -> bool:
        target = self._safe_resolve(key)
        if target.exists():
            target.unlink()
            return True
        return False

    def exists(self, key: str) -> bool:
        return self._safe_resolve(key).exists()

    def local_path(self, key: str) -> Path | None:
        return self._safe_resolve(key)


def get_storage() -> StorageBackend:
    settings = get_settings()
    if settings.storage_provider == "local":
        return LocalStorageBackend()
    raise NotImplementedError("Only local storage provider is active")
