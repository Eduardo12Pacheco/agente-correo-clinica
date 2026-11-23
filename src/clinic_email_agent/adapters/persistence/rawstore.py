"""Filesystem content-addressed raw store (D37, S6).

Files live at ``<root>/<first two hex>/<sha256>.eml``. Writes go to a temporary
file in the same directory and are renamed atomically, so a crash never leaves a
partially written message behind.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path


class FilesystemRawStore:
    """``RawStorePort`` implementation over a local directory."""

    def __init__(self, root: Path | str) -> None:
        self._root = Path(root)

    @property
    def root(self) -> Path:
        """Directory that holds the raw messages."""
        return self._root

    def _path(self, sha256: str) -> Path:
        return self._root / sha256[:2] / f"{sha256}.eml"

    def put(self, raw: bytes) -> str:
        """Persist ``raw`` atomically and return its SHA-256 digest."""
        digest = hashlib.sha256(raw).hexdigest()
        destination = self._path(digest)
        if destination.exists():
            return digest
        destination.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary_name = tempfile.mkstemp(
            dir=destination.parent, prefix=f".{digest}.", suffix=".tmp"
        )
        try:
            with os.fdopen(handle, "wb") as temporary:
                temporary.write(raw)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_name, destination)
        except BaseException:
            Path(temporary_name).unlink(missing_ok=True)
            raise
        return digest

    def get(self, sha256: str) -> bytes:
        """Return the stored bytes; raise ``FileNotFoundError`` when absent."""
        return self._path(sha256).read_bytes()

    def delete(self, sha256: str) -> None:
        """Delete the stored bytes; an absent digest is a no-op."""
        self._path(sha256).unlink(missing_ok=True)

    def exists(self, sha256: str) -> bool:
        """Return whether the digest is present."""
        return self._path(sha256).is_file()
