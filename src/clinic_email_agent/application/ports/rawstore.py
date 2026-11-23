"""Content-addressed raw message store port (D37, S6)."""

from __future__ import annotations

from typing import Protocol


class RawStorePort(Protocol):
    """Store raw ``.eml`` bytes by SHA-256 and load or delete them later."""

    def put(self, raw: bytes) -> str:
        """Persist ``raw`` atomically and return its SHA-256 hex digest."""
        ...

    def get(self, sha256: str) -> bytes:
        """Return the stored bytes; raise ``FileNotFoundError`` when absent."""
        ...

    def delete(self, sha256: str) -> None:
        """Delete the stored bytes; deleting an absent digest is a no-op."""
        ...

    def exists(self, sha256: str) -> bool:
        """Return whether the digest is present."""
        ...
