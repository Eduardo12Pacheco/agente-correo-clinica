"""SQLAlchemy implementation of the append-only audit chain (D34, S46)."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import AuditEventRow
from clinic_email_agent.application.ports.audit import AuditRow, ChainStatus
from clinic_email_agent.application.services.audit import (
    GENESIS_HASH,
    audit_hash,
    audit_row_payload,
    canonical_audit_json,
)


def _audit_row(row: AuditEventRow) -> AuditRow:
    return AuditRow(
        seq=row.seq,
        ts=datetime.fromisoformat(row.ts),
        actor=row.actor,
        event=row.event,
        subject_type=row.subject_type,
        subject_id=row.subject_id,
        payload=dict(json.loads(row.payload_json)),
        prev_hash=row.prev_hash,
        hash=row.hash,
    )


class SqlAuditRepo:
    """Append-only hash chain serialised per process and per SQLite write lock."""

    def __init__(self, sessions: sessionmaker[Session], engine: Engine) -> None:
        self._sessions = sessions
        self._engine = engine
        self._lock = threading.Lock()

    def append(  # noqa: PLR0913 - explicit audit event API
        self,
        actor: str,
        event: str,
        subject_type: str,
        subject_id: str,
        payload: dict[str, Any],
        *,
        ts: datetime,
    ) -> AuditRow:
        ts_iso = ts.isoformat(timespec="microseconds")
        with self._lock:
            connection = self._engine.raw_connection()
            try:
                cursor = connection.cursor()
                try:
                    cursor.execute("BEGIN IMMEDIATE")
                    last = cursor.execute(
                        "SELECT seq, hash FROM audit_events ORDER BY seq DESC LIMIT 1"
                    ).fetchone()
                    seq = int(last[0]) + 1 if last is not None else 1
                    prev_hash = str(last[1]) if last is not None else GENESIS_HASH
                    canonical = canonical_audit_json(
                        audit_row_payload(
                            seq=seq,
                            ts_iso=ts_iso,
                            actor=actor,
                            event=event,
                            subject_type=subject_type,
                            subject_id=subject_id,
                            payload=payload,
                        )
                    )
                    digest = audit_hash(prev_hash, canonical)
                    cursor.execute(
                        "INSERT INTO audit_events "
                        "(seq, ts, actor, event, subject_type, subject_id, "
                        "payload_json, prev_hash, hash) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            seq,
                            ts_iso,
                            actor,
                            event,
                            subject_type,
                            subject_id,
                            canonical_audit_json(payload),
                            prev_hash,
                            digest,
                        ),
                    )
                    connection.commit()
                except BaseException:
                    connection.rollback()
                    raise
                finally:
                    cursor.close()
            finally:
                connection.close()
        return AuditRow(
            seq=seq,
            ts=ts,
            actor=actor,
            event=event,
            subject_type=subject_type,
            subject_id=subject_id,
            payload=dict(payload),
            prev_hash=prev_hash,
            hash=digest,
        )

    def verify(self) -> ChainStatus:
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(
                    AuditEventRow.seq,
                    AuditEventRow.ts,
                    AuditEventRow.actor,
                    AuditEventRow.event,
                    AuditEventRow.subject_type,
                    AuditEventRow.subject_id,
                    AuditEventRow.payload_json,
                    AuditEventRow.prev_hash,
                    AuditEventRow.hash,
                ).order_by(AuditEventRow.seq)
            ).all()
        previous = GENESIS_HASH
        expected_seq = 1
        for row in rows:
            if row.seq != expected_seq:
                return ChainStatus(
                    ok=False,
                    events=len(rows),
                    broken_at=row.seq,
                    detail=f"sequence gap: expected {expected_seq}, found {row.seq}",
                )
            canonical = canonical_audit_json(
                audit_row_payload(
                    seq=row.seq,
                    ts_iso=row.ts,
                    actor=row.actor,
                    event=row.event,
                    subject_type=row.subject_type,
                    subject_id=row.subject_id,
                    payload=json.loads(row.payload_json),
                )
            )
            digest = audit_hash(previous, canonical)
            if row.prev_hash != previous or row.hash != digest:
                return ChainStatus(
                    ok=False,
                    events=len(rows),
                    broken_at=row.seq,
                    detail=f"hash mismatch at seq {row.seq}",
                )
            previous = row.hash
            expected_seq += 1
        return ChainStatus(ok=True, events=len(rows))

    def tail(self, limit: int = 50) -> list[AuditRow]:
        with self._sessions() as session:
            rows = session.scalars(
                select(AuditEventRow).order_by(AuditEventRow.seq.desc()).limit(limit)
            ).all()
            return [_audit_row(row) for row in reversed(rows)]
