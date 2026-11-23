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


def test_process_since_requires_a_valid_instant(clinic_home, run_cli) -> None:
    result = run_cli(clinic_home, "process", "--since", "not-a-date", "--model", "fake")
    assert result.returncode == 2
    assert "ISO-8601" in result.stderr


def test_process_since_reads_the_simulator_mailbox(tmp_path: Path, run_cli) -> None:
    """Mailbox mode: injected simulator emails are processed in uid order (T15)."""
    from clinic_email_agent.adapters.config import AgentSettings  # noqa: PLC0415
    from clinic_email_agent.adapters.mail.simulator import SimulatorMailbox  # noqa: PLC0415
    from clinic_email_agent.adapters.persistence.db import (  # noqa: PLC0415
        open_engine,
        run_migrations,
        session_factory,
    )
    from clinic_email_agent.adapters.persistence.rawstore import (  # noqa: PLC0415
        FilesystemRawStore,
    )
    from clinic_email_agent.adapters.persistence.repositories import (  # noqa: PLC0415
        SqlAccountRepo,
        SqlMessageRepo,
    )
    from clinic_email_agent.application.ports.repositories import AccountRecord  # noqa: PLC0415
    from clinic_email_agent.domain.clock import DEMO_NOW, FixedClock  # noqa: PLC0415

    home = tmp_path / "home"
    seed = run_cli(home, "seed")
    assert seed.returncode == 0, seed.stderr
    settings = AgentSettings(home=home, llm_provider="fake", embed_provider="fake", demo_clock=True)
    settings.ensure_directories()
    engine = open_engine(settings.db_path)
    run_migrations(engine)
    sessions = session_factory(engine)
    accounts = SqlAccountRepo(sessions)
    accounts.upsert(AccountRecord(id="sim", name="Simulador", kind="simulator"))
    messages = SqlMessageRepo(sessions)
    raw = FilesystemRawStore(settings.raw_dir)
    mailbox = SimulatorMailbox(
        account_id="sim",
        messages=messages,
        accounts=accounts,
        raw_store=raw,
        clock=FixedClock(DEMO_NOW),
    )
    for name in ("A01", "A05", "H01"):
        mailbox.deliver((CORPUS / f"{name}.eml").read_bytes())
    engine.dispose()

    result = run_cli(
        home,
        "process",
        "--since",
        "2026-12-01T00:00:00-05:00",
        "--model",
        "fake",
        "--json",
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["report"]["fetched"] == 3
    assert payload["report"]["processed"] == 3
    assert [row["outcome"] for row in payload["emails"]] == [
        "processed",
        "processed",
        "quarantined",
    ]
