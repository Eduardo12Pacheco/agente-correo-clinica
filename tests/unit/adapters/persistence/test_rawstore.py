"""Filesystem raw store: content-addressed, atomic and idempotent (D37, S6)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from clinic_email_agent.adapters.persistence.rawstore import FilesystemRawStore


@pytest.mark.unit
def test_put_get_delete_round_trip(tmp_path: Path) -> None:
    store = FilesystemRawStore(tmp_path / "mail" / "raw")
    raw = b"From: a@b.example\nSubject: hola\n\nCuerpo"
    digest = store.put(raw)
    assert digest == hashlib.sha256(raw).hexdigest()
    assert store.get(digest) == raw
    assert store.exists(digest)
    store.delete(digest)
    assert not store.exists(digest)
    with pytest.raises(FileNotFoundError):
        store.get(digest)


@pytest.mark.unit
def test_content_addressed_layout(tmp_path: Path) -> None:
    root = tmp_path / "raw"
    store = FilesystemRawStore(root)
    raw = b"contenido"
    digest = store.put(raw)
    expected = root / digest[:2] / f"{digest}.eml"
    assert expected.is_file()
    assert expected.read_bytes() == raw


@pytest.mark.unit
def test_put_is_idempotent(tmp_path: Path) -> None:
    store = FilesystemRawStore(tmp_path / "raw")
    raw = b"mismo contenido"
    first = store.put(raw)
    second = store.put(raw)
    assert first == second
    files = list((tmp_path / "raw").rglob("*.eml"))
    assert len(files) == 1


@pytest.mark.unit
def test_delete_missing_is_idempotent(tmp_path: Path) -> None:
    store = FilesystemRawStore(tmp_path / "raw")
    store.delete("0" * 64)


@pytest.mark.unit
def test_atomic_write_leaves_no_partial_file_on_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FilesystemRawStore(tmp_path / "raw")

    def boom(source: str, destination: str) -> None:
        raise OSError("simulated crash")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="simulated crash"):
        store.put(b"contenido que no debe quedar parcial")
    assert not any(path.is_file() for path in (tmp_path / "raw").rglob("*"))
