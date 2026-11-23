"""Checkpointer construction tests (D7, S40)."""

from __future__ import annotations

from pathlib import Path

from clinic_email_agent.adapters.persistence.checkpointer import open_checkpointer


def test_checkpointer_is_initialised_with_wal(tmp_path: Path) -> None:
    box = open_checkpointer(tmp_path / "checkpoints.sqlite")
    try:
        tables = {
            row[0]
            for row in box.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "checkpoints" in tables
        mode = box.connection.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode == "wal"
        assert box.saver is not None
    finally:
        box.close()
