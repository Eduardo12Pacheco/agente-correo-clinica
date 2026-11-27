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


def test_mail_accounts_and_send_test(clinic_home, run_cli) -> None:
    listing = run_cli(clinic_home, "mail", "accounts", "list")
    assert listing.returncode == 0, listing.stderr
    assert "sim" in listing.stdout
    added = run_cli(
        clinic_home,
        "mail",
        "accounts",
        "add",
        "--id",
        "imap-local",
        "--kind",
        "imap",
        "--host",
        "127.0.0.1",
        "--imap-port",
        "23993",
        "--smtp-port",
        "23465",
        "--security",
        "ssl",
        "--no-verify-certs",
        "--user",
        "citas@ceibo-dental.example",
    )
    assert added.returncode == 0, added.stderr
    listing = run_cli(clinic_home, "mail", "accounts", "list")
    assert "imap-local" in listing.stdout
    sent = run_cli(
        clinic_home,
        "mail",
        "send-test",
        "--to",
        "ana@paciente.example",
        "--account",
        "sim",
    )
    assert sent.returncode == 0, sent.stderr
    assert "Sent" in sent.stdout
    removed = run_cli(clinic_home, "mail", "accounts", "remove", "imap-local")
    assert removed.returncode == 0, removed.stderr


def test_send_test_runs_through_the_guarded_sender(clinic_home, run_cli) -> None:
    blocked = run_cli(
        clinic_home,
        "mail",
        "send-test",
        "--to",
        "ana@paciente.example",
        "--account",
        "sim",
        "--body",
        "Visite https://sitio-no-permitido.example para más información.",
    )
    assert blocked.returncode == 1, blocked.stdout + blocked.stderr
    assert "blocked by the output filter" in blocked.stdout
    csv_path = clinic_home / "audit.csv"
    exported = run_cli(clinic_home, "audit", "export", "--csv", str(csv_path))
    assert exported.returncode == 0, exported.stderr
    assert "policy.blocked_output" in csv_path.read_text(encoding="utf-8")
    audit = run_cli(clinic_home, "audit", "verify")
    assert audit.returncode == 0, audit.stderr


def test_watch_help_and_invalid_account(clinic_home, run_cli) -> None:
    help_result = run_cli(clinic_home, "watch", "--help")
    assert help_result.returncode == 0
    assert "--account" in help_result.stdout
    unknown = run_cli(clinic_home, "watch", "--account", "nope")
    assert unknown.returncode == 1
    assert "Unknown mail account" in unknown.stdout
