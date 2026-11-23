"""Auto-send rate limiter tests (D27, D31)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.adapters.persistence import repositories
from clinic_email_agent.adapters.persistence.db import open_engine, run_migrations, session_factory
from clinic_email_agent.application.ports.repositories import AutoSendLogRecord
from clinic_email_agent.application.services.ratelimit import RateLimiter
from clinic_email_agent.domain.clock import FixedClock

TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


@pytest.fixture
def limiter(tmp_path: Path) -> RateLimiter:
    engine = open_engine(tmp_path / "rate.sqlite")
    run_migrations(engine)
    repo = repositories.SqlAutoSendLogRepo(session_factory(engine))
    return RateLimiter(repo, FixedClock(NOW))


def test_recipient_hash_is_stable_and_case_insensitive() -> None:
    assert RateLimiter.hash_recipient("Ana@Example.COM") == RateLimiter.hash_recipient(
        "ana@example.com"
    )
    assert RateLimiter.hash_recipient("ana@example.com") != RateLimiter.hash_recipient(
        "otro@example.com"
    )


def test_per_sender_limit(limiter: RateLimiter) -> None:
    recipient = limiter.hash_recipient("ana@example.com")
    for index in range(3):
        limiter.repo.add(
            AutoSendLogRecord(
                id=f"l{index}",
                ts=NOW - timedelta(hours=index),
                recipient_hash=recipient,
                kind="ack",
            )
        )
    assert limiter.check(recipient, "ack").allowed is False
    assert limiter.check(recipient, "ack").reason == "rate_sender"
    assert limiter.check(recipient, "auto").allowed is True


def test_old_entries_do_not_count(limiter: RateLimiter) -> None:
    recipient = limiter.hash_recipient("ana@example.com")
    for index in range(3):
        limiter.repo.add(
            AutoSendLogRecord(
                id=f"old{index}",
                ts=NOW - timedelta(days=2),
                recipient_hash=recipient,
                kind="ack",
            )
        )
    assert limiter.check(recipient, "ack").allowed is True


def test_global_hourly_limit(limiter: RateLimiter) -> None:
    for index in range(30):
        limiter.repo.add(
            AutoSendLogRecord(
                id=f"g{index}",
                ts=NOW - timedelta(minutes=index),
                recipient_hash=f"h{index}",
                kind="auto",
            )
        )
    verdict = limiter.check(limiter.hash_recipient("new@example.com"), "auto")
    assert verdict.allowed is False
    assert verdict.reason == "rate_global"


def test_record_persists_an_entry(limiter: RateLimiter) -> None:
    recipient = limiter.hash_recipient("ana@example.com")
    entry = limiter.record(recipient, "auto", ticket_id="tk1")
    assert entry.recipient_hash == recipient
    assert limiter.repo.count_since(recipient, "auto", NOW - timedelta(hours=1)) == 1


def test_has_for_ticket_persists_the_acknowledgement_guard(limiter: RateLimiter) -> None:
    recipient = limiter.hash_recipient("ana@example.com")
    limiter.record(recipient, "ack", ticket_id="tk-1")
    assert limiter.repo.has_for_ticket("tk-1", "ack") is True
    assert limiter.repo.has_for_ticket("tk-1", "auto") is False
    assert limiter.repo.has_for_ticket("tk-2", "ack") is False
