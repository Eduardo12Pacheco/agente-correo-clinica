"""``clinic-mail process`` end-to-end behaviour (S49/S50, T14)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.e2e.conftest import CORPUS

pytestmark = pytest.mark.e2e


def _subset(tmp_path: Path, names: tuple[str, ...] = ("A01", "A05", "H01")) -> Path:
    directory = tmp_path / "subset"
    directory.mkdir()
    for name in names:
        shutil.copyfile(CORPUS / f"{name}.eml", directory / f"{name}.eml")
    return directory


def test_process_directory_prints_outcomes(clinic_home, run_cli, tmp_path: Path) -> None:
    result = run_cli(
        clinic_home, "process", "--from-dir", str(_subset(tmp_path)), "--model", "fake"
    )
    assert result.returncode == 0, result.stderr
    assert "auto_send" in result.stdout
    assert "quarantine" in result.stdout
    assert "Outcomes:" in result.stdout


def test_process_json_is_machine_readable(clinic_home, run_cli, tmp_path: Path) -> None:
    result = run_cli(
        clinic_home,
        "process",
        "--from-dir",
        str(_subset(tmp_path, ("A02", "A06", "H02"))),
        "--model",
        "fake",
        "--json",
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert [row["id"] for row in payload["emails"]] == ["A02", "A06", "H02"]
    assert [row["outcome"] for row in payload["emails"]] == [
        "auto_send",
        "auto_send",
        "quarantine",
    ]


def test_process_since_requires_a_mailbox(clinic_home, run_cli) -> None:
    result = run_cli(clinic_home, "process", "--since", "2026-12-01", "--model", "fake")
    assert result.returncode == 2
    assert "requires a mailbox account" in result.stderr
