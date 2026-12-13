from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class StorageBackend(ABC):
    """Abstract document storage backend for local filesystem or Amazon S3."""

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
