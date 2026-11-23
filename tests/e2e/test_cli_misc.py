"""Graph, audit, doctor and version CLI surfaces (S41/S46/S49, T14)."""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.e2e


def test_graph_check_matches_the_committed_export(clinic_home, run_cli) -> None:
    result = run_cli(clinic_home, "graph", "--check", str(REPO_ROOT / "docs" / "graph.md"))
    assert result.returncode == 0, result.stderr
    assert "up to date" in result.stdout


def test_audit_verify_reports_the_intact_chain(clinic_home, run_cli) -> None:
    result = run_cli(clinic_home, "audit", "verify")
    assert result.returncode == 0, result.stderr
    assert "chain intact" in result.stdout


def test_doctor_offline_and_version(clinic_home, run_cli) -> None:
    doctor = run_cli(clinic_home, "doctor", "--offline")
    assert doctor.returncode == 0, doctor.stdout + doctor.stderr
    assert "sla" in doctor.stdout
    version = run_cli(clinic_home, "version")
    assert version.returncode == 0
    assert "clinic-mail " in version.stdout
