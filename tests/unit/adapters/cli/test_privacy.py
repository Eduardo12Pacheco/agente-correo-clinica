"""``clinic-mail privacy erase`` CLI surface (S39/S49, T25)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clinic_email_agent.adapters.cli.main import app


@pytest.fixture
def seeded_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Seed a throwaway CLINIC_HOME so the command runs against real data."""
    home = tmp_path / "privacy-home"
    home.mkdir()
    monkeypatch.setenv("CLINIC_HOME", str(home))
    monkeypatch.setenv("CLINIC_LLM_PROVIDER", "fake")
    monkeypatch.setenv("CLINIC_EMBED_PROVIDER", "fake")
    result = CliRunner().invoke(app, ["seed"])
    assert result.exit_code == 0, result.output
    return home


def _patient(home: Path) -> tuple[str, ...]:
    with sqlite3.connect(home / "clinic.sqlite") as connection:
        row = connection.execute(
            "SELECT full_name, cedula, email, phone, erased_at FROM patients WHERE id = 'P0007'"
        ).fetchone()
    assert row is not None
    return tuple(str(value) for value in row)


def test_help_lists_the_erase_command() -> None:
    group = CliRunner().invoke(app, ["privacy", "--help"])
    assert group.exit_code == 0, group.output
    assert "erase" in group.output

    command = CliRunner().invoke(app, ["privacy", "erase", "--help"])
    assert command.exit_code == 0, command.output
    assert "--yes" in command.output
    assert "patient_id" in command.output


def test_erase_requires_confirmation_before_touching_data(seeded_home: Path) -> None:
    before = _patient(seeded_home)

    result = CliRunner().invoke(app, ["privacy", "erase", "P0007"], input="n\n")

    assert result.exit_code != 0
    assert _patient(seeded_home) == before


def test_erase_anonymises_the_patient_and_prints_counts(seeded_home: Path) -> None:
    result = CliRunner().invoke(app, ["privacy", "erase", "P0007", "--yes"])

    assert result.exit_code == 0, result.output
    assert "Erased P0007" in result.stdout
    assert "0 messages anonymised" in result.stdout
    assert "0 raw files deleted" in result.stdout
    assert "chain intact" in result.stdout
    assert "Ibán Gálvez Rojas" not in result.output
    full_name, _cedula, email, _phone, erased_at = _patient(seeded_home)
    assert full_name == "[suprimido]"
    assert email == "erased-P0007@invalid.example"
    assert erased_at != "None"


def test_erase_unknown_patient_exits_non_zero(seeded_home: Path) -> None:
    result = CliRunner().invoke(app, ["privacy", "erase", "P9999", "--yes"])

    assert result.exit_code == 1
    assert "patient not found: P9999" in result.output
