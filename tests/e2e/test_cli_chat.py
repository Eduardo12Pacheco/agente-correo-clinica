"""``clinic-mail chat --script`` end-to-end (S50, T14)."""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.e2e


def test_smoke_script_shows_the_three_outcomes(clinic_home, run_cli) -> None:
    script = REPO_ROOT / "tests" / "fixtures" / "smoke.txt"
    result = run_cli(clinic_home, "chat", "--model", "fake", "--script", str(script))
    assert result.returncode == 0, result.stderr
    for outcome in ("auto_send", "queue", "quarantine"):
        assert outcome in result.stdout
