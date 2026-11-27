"""``clinic-mail privacy erase`` on a seeded, mail-processing store (S39, T25)."""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.e2e.conftest import CORPUS

pytestmark = pytest.mark.e2e


def _business_text(home: Path) -> Iterator[tuple[str, str]]:
    """Yield ``(table, joined_row_text)`` for every business text column."""
    with sqlite3.connect(home / "clinic.sqlite") as connection:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'kb_%' "
                "AND name NOT IN ('alembic_version', 'ticket_seq')"
            )
        ]
        for table in tables:
            columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]
            selected = ", ".join(f'"{column}"' for column in columns)
            for row in connection.execute(f'SELECT {selected} FROM "{table}"'):  # noqa: S608
                joined = " ".join(str(value) for value in row if value is not None)
                yield table, joined


def _patient_secrets(home: Path) -> tuple[str, ...]:
    with sqlite3.connect(home / "clinic.sqlite") as connection:
        connection.row_factory = sqlite3.Row
        patient = connection.execute(
            "SELECT full_name, cedula, email, phone FROM patients WHERE id = 'P0007'"
        ).fetchone()
        clinical = connection.execute(
            "SELECT notes FROM clinical_records WHERE patient_id = 'P0007'"
        ).fetchone()
    assert patient is not None
    assert clinical is not None
    values = [str(patient[column]) for column in ("full_name", "cedula", "email", "phone")]
    values.extend(str(value) for value in clinical if value)
    return tuple(values)


def test_erase_removes_patient_data_and_keeps_the_audit_chain(
    clinic_home: Path, run_cli: Callable[..., subprocess.CompletedProcess[str]], tmp_path: Path
) -> None:
    inbox = tmp_path / "b01"
    inbox.mkdir()
    shutil.copyfile(CORPUS / "B01.eml", inbox / "B01.eml")
    processed = run_cli(clinic_home, "process", "--from-dir", str(inbox), "--model", "fake")
    assert processed.returncode == 0, processed.stderr

    secrets = _patient_secrets(clinic_home)
    patient_email = secrets[2]
    with sqlite3.connect(clinic_home / "clinic.sqlite") as connection:
        digest = connection.execute(
            "SELECT raw_sha256 FROM mail_messages WHERE lower(from_addr) = ?",
            (patient_email.lower(),),
        ).fetchone()[0]
        appointments_before = connection.execute(
            "SELECT COUNT(*) FROM appointments WHERE patient_id = 'P0007'"
        ).fetchone()[0]
    assert appointments_before >= 1
    raw_file = clinic_home / "mail" / "raw" / digest[:2] / f"{digest}.eml"
    assert raw_file.is_file()

    result = run_cli(
        clinic_home,
        "privacy",
        "erase",
        "P0007",
        "--yes",
    )
    assert result.returncode == 0, result.stderr
    assert "messages anonymised" in result.stdout
    assert "raw files deleted" in result.stdout
    for secret in secrets:
        assert secret not in result.stdout

    joined = "\n".join(text for _table, text in _business_text(clinic_home))
    for secret in secrets:
        assert secret not in joined, f"personal data survived in the store: {secret}"
    assert raw_file.is_file() is False
    with sqlite3.connect(clinic_home / "clinic.sqlite") as connection:
        appointments_after = connection.execute(
            "SELECT COUNT(*) FROM appointments WHERE patient_id = 'P0007'"
        ).fetchone()[0]
    assert appointments_after == 0

    verified = run_cli(clinic_home, "audit", "verify")
    assert verified.returncode == 0, verified.stderr
    assert "chain intact" in verified.stdout
    with sqlite3.connect(clinic_home / "clinic.sqlite") as connection:
        last_event = connection.execute(
            "SELECT event FROM audit_events ORDER BY seq DESC LIMIT 1"
        ).fetchone()[0]
    assert last_event == "privacy.erased"
