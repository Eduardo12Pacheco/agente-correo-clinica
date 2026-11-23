"""Draft queue, revisions, diff and approval delegation (S35, T13)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.repositories import (
    SqlDraftRepo,
    SqlThreadRepo,
)
from clinic_email_agent.application.ports.repositories import ThreadRecord
from clinic_email_agent.application.services.drafts import (
    DraftConflict,
    DraftService,
    compute_word_diff,
)
from clinic_email_agent.application.services.events import null_event_bus
from clinic_email_agent.domain.clock import FixedClock
from clinic_email_agent.domain.enums import DraftStatus, RiskFlag
from tests.support.fakes import FakeAudit

CLINIC_TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)


@pytest.fixture
def drafts(tmp_path):
    engine = open_engine(tmp_path / "clinic.sqlite")
    run_migrations(engine)
    sessions = session_factory(engine)
    threads = SqlThreadRepo(sessions)
    threads.create(
        ThreadRecord(
            id="T-1",
            subject_norm="precio limpieza",
            last_message_at=NOW,
            created_at=NOW,
        )
    )
    repo = SqlDraftRepo(sessions)
    audit = FakeAudit()
    service = DraftService(
        drafts=repo,
        audit=audit,
        events=null_event_bus(),
        clock=FixedClock(NOW),
    )
    return service, repo, threads, audit


def _create(service: DraftService):
    return service.create_pending(
        thread_id="T-1",
        ticket_id="TK-1",
        message_id="M-1",
        subject="Re: Precio [CEI-2026-000001]",
        body_text="La limpieza dental tiene un costo de $40.00 y dura 45 minutos [1].",
        citations=[],
        proposed_actions=[],
        policy={"outcome": "queue", "rule_id": "R10"},
        flags=[RiskFlag.LOW_CONFIDENCE],
        confidence=0.7,
        graph_thread_id="msg-M-1",
    )


def test_word_diff_reports_insertions_and_deletions() -> None:
    diff = compute_word_diff(
        "La limpieza cuesta cuarenta", "La limpieza tiene un costo de cuarenta"
    )
    assert diff["stats"]["added"] > 0
    assert any(segment["op"] == "insert" for segment in diff["segments"])


def test_create_pending_supersedes_older_and_audits(drafts) -> None:
    service, repo, _threads, audit = drafts
    first = _create(service)
    second = _create(service)
    assert repo.get(first.id).status is DraftStatus.SUPERSEDED
    assert repo.get(second.id).status is DraftStatus.PENDING
    assert "draft.created" in audit.events()


def test_save_revision_records_diff_and_updates_content(drafts) -> None:
    service, repo, _threads, audit = drafts
    draft = _create(service)
    result = service.save_revision(
        draft.id,
        user="recepcion",
        body_text="La limpieza dental tiene un costo de $40.00 y dura 45 minutos.",
        subject="Re: Precio [CEI-2026-000001]",
    )
    revisions = repo.revisions(draft.id)
    assert len(revisions) == 2
    assert revisions[0].rev == 0
    assert revisions[0].author_kind == "agent"
    assert revisions[1].rev == 1
    assert result.stats["removed"] >= 1
    assert "draft.edited" in audit.events()
    assert repo.get(draft.id).body_text.endswith("45 minutos.")


def test_save_revision_rejects_approved_draft(drafts) -> None:
    service, repo, _threads, _audit = drafts
    draft = _create(service)
    repo.set_status(draft.id, DraftStatus.SENT)
    with pytest.raises(DraftConflict):
        service.save_revision(draft.id, user="recepcion", body_text="otra cosa")
