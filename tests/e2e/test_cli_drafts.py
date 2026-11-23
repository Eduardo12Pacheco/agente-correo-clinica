"""``clinic-mail drafts`` approval loop end-to-end (S35/S50, T14)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.e2e.conftest import CORPUS

pytestmark = pytest.mark.e2e


def test_b01_draft_can_be_approved(clinic_home, run_cli, tmp_path: Path) -> None:
    directory = tmp_path / "b01"
    directory.mkdir()
    shutil.copyfile(CORPUS / "B01.eml", directory / "B01.eml")
    processed = run_cli(
        clinic_home,
        "process",
        "--from-dir",
        str(directory),
        "--model",
        "fake",
        "--json",
    )
    assert processed.returncode == 0, processed.stderr
    draft_id = json.loads(processed.stdout)["emails"][0]["draft_id"]
    assert draft_id

    listing = run_cli(clinic_home, "drafts", "list", "--status", "pending")
    assert listing.returncode == 0, listing.stderr
    assert draft_id[:8] in listing.stdout

    approved = run_cli(clinic_home, "drafts", "approve", draft_id, "--operator", "recepcion")
    assert approved.returncode == 0, approved.stderr
    assert "sent" in approved.stdout

    shown = run_cli(clinic_home, "drafts", "show", draft_id)
    assert shown.returncode == 0, shown.stderr
    assert "sent" in shown.stdout


def test_reject_requires_a_reason(clinic_home, run_cli) -> None:
    result = run_cli(
        clinic_home,
        "drafts",
        "reject",
        "00000000-0000-0000-0000-000000000000",
        "--reason",
        "no",
    )
    assert result.returncode == 1
