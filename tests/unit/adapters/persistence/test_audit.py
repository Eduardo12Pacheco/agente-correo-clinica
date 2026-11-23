"""Hash-chained audit log tests (D34, S46)."""

from __future__ import annotations

import shutil
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError, OperationalError

from clinic_email_agent.adapters.persistence import repositories
from clinic_email_agent.adapters.persistence.db import open_engine, run_migrations, session_factory
from clinic_email_agent.application.services.audit import AuditService, canonical_audit_json
from clinic_email_agent.domain.clock import FixedClock

TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


@pytest.fixture
def engine(tmp_path: Path):
    engine = open_engine(tmp_path / "audit.sqlite")
    run_migrations(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def audit(engine: Engine) -> repositories.SqlAuditRepo:
    return repositories.SqlAuditRepo(session_factory(engine), engine)


class TestCanonicalJson:
    def test_key_order_does_not_change_the_hash_input(self) -> None:
        assert canonical_audit_json({"b": 1, "a": {"z": 2, "y": 3}}) == canonical_audit_json(
            {"a": {"y": 3, "z": 2}, "b": 1}
        )

    def test_is_compact_utf8_json(self) -> None:
        assert canonical_audit_json({"a": "cédula"}) == '{"a":"cédula"}'


class TestAppendAndVerify:
    def test_genesis_and_order(self, audit) -> None:
        first = audit.append("system", "mail.received", "message", "m1", {"size": 10}, ts=NOW)
        second = audit.append("system", "mail.parsed", "message", "m1", {}, ts=NOW)
        assert first.seq == 1
        assert first.prev_hash == "0" * 64
        assert second.seq == 2
        assert second.prev_hash == first.hash
        assert first.hash != second.hash
        status = audit.verify()
        assert status.ok is True
        assert status.events == 2
        assert status.broken_at is None

    def test_tail_returns_the_latest_events(self, audit) -> None:
        for index in range(5):
            audit.append("system", "test", "message", f"m{index}", {}, ts=NOW)
        tail = audit.tail(2)
        assert [row.seq for row in tail] == [4, 5]

    def test_200_concurrent_appends_keep_the_chain_intact(self, audit) -> None:
        errors: list[BaseException] = []
        lock = threading.Lock()

        def worker() -> None:
            try:
                for _ in range(50):
                    audit.append("system", "concurrent", "message", "m", {"n": 1}, ts=NOW)
            except BaseException as exc:  # pragma: no cover - only on a real failure
                with lock:
                    errors.append(exc)

        workers = [threading.Thread(target=worker) for _ in range(4)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        assert errors == []
        status = audit.verify()
        assert status.ok is True
        assert status.events == 200
        assert [row.seq for row in audit.tail(200)] == list(range(1, 201))

    def test_update_is_rejected_by_the_trigger(self, audit, engine: Engine) -> None:
        audit.append("system", "test", "message", "m1", {}, ts=NOW)
        with pytest.raises((IntegrityError, OperationalError)), engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE audit_events SET payload_json = '{\"tampered\":true}' WHERE seq = 1"
            )

    def test_delete_is_rejected_by_the_trigger(self, audit, engine: Engine) -> None:
        audit.append("system", "test", "message", "m1", {}, ts=NOW)
        with pytest.raises((IntegrityError, OperationalError)), engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM audit_events WHERE seq = 1")

    def test_tampering_with_triggers_dropped_is_detected(
        self, audit, engine: Engine, tmp_path: Path
    ) -> None:
        for index in range(3):
            audit.append("system", "test", "message", f"m{index}", {"n": index}, ts=NOW)
        engine.dispose()

        copy = tmp_path / "tampered.sqlite"
        shutil.copy(tmp_path / "audit.sqlite", copy)
        copy_engine = open_engine(copy)
        with copy_engine.begin() as connection:
            connection.exec_driver_sql("DROP TRIGGER audit_no_update")
            connection.exec_driver_sql(
                "UPDATE audit_events SET payload_json = '{\"tampered\":true}' WHERE seq = 2"
            )
        copy_engine.dispose()

        tampered = repositories.SqlAuditRepo(session_factory(open_engine(copy)), open_engine(copy))
        status = tampered.verify()
        assert status.ok is False
        assert status.broken_at == 2

    def test_deleting_a_middle_row_is_detected(self, audit, engine: Engine, tmp_path: Path) -> None:
        for index in range(3):
            audit.append("system", "test", "message", f"m{index}", {}, ts=NOW)
        engine.dispose()
        copy = tmp_path / "deleted.sqlite"
        shutil.copy(tmp_path / "audit.sqlite", copy)
        copy_engine = open_engine(copy)
        with copy_engine.begin() as connection:
            connection.exec_driver_sql("DROP TRIGGER audit_no_delete")
            connection.exec_driver_sql("DELETE FROM audit_events WHERE seq = 2")
        copy_engine.dispose()
        status = repositories.SqlAuditRepo(
            session_factory(open_engine(copy)), open_engine(copy)
        ).verify()
        assert status.ok is False
        assert status.broken_at == 3


class TestAuditService:
    def test_appends_with_the_injected_clock_and_verifies(self, audit) -> None:
        service = AuditService(audit, FixedClock(NOW))
        row = service.append("recepcion", "draft.approved", "draft", "d1", {"revision": 2})
        assert row.ts == NOW
        assert audit.verify().ok is True
