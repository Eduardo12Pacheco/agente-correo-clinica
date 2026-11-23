"""Settings, users, traces, auto-send logs and evaluation repositories."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import (
    AutoSendLogRow,
    EvalResultRow,
    EvalRunRow,
    SettingsKvRow,
    TraceRow,
    TraceSpanRow,
    UserRow,
)
from clinic_email_agent.application.ports.repositories import (
    AutoSendLogRecord,
    EvalResultRecord,
    EvalRunRecord,
    TraceRecord,
    TraceSpanRecord,
    UserRecord,
)
from clinic_email_agent.domain.enums import Role


class SqlSettingsRepo:
    """Key/value settings persisted as JSON values (never secrets)."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def get(self, key: str) -> Any | None:
        with self._sessions() as session:
            row = session.get(SettingsKvRow, key)
            return None if row is None else row.value_json

    def set(self, key: str, value: Any, *, updated_by: str | None = None) -> None:
        with self._sessions() as session:
            row = session.get(SettingsKvRow, key)
            if row is None:
                row = SettingsKvRow(key=key)
                session.add(row)
            row.value_json = value
            row.updated_by = updated_by
            row.updated_at = datetime.now().astimezone()
            session.commit()

    def all(self) -> dict[str, Any]:
        with self._sessions() as session:
            rows = session.scalars(select(SettingsKvRow).order_by(SettingsKvRow.key)).all()
            return {row.key: row.value_json for row in rows}


class SqlUserRepo:
    """SQLAlchemy ``UserRepo``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def by_username(self, username: str) -> UserRecord | None:
        with self._sessions() as session:
            row = session.scalar(select(UserRow).where(UserRow.username == username))
            return _user(row) if row is not None else None

    def create(self, user: UserRecord) -> None:
        with self._sessions() as session:
            session.add(
                UserRow(
                    id=user.id,
                    username=user.username,
                    password_hash=user.password_hash,
                    role=user.role.value,
                    disabled=user.disabled,
                    created_at=user.created_at,
                )
            )
            session.commit()

    def count(self) -> int:
        with self._sessions() as session:
            return int(session.scalar(select(func.count()).select_from(UserRow)) or 0)

    def list(self) -> list[UserRecord]:
        with self._sessions() as session:
            rows = session.scalars(select(UserRow).order_by(UserRow.username)).all()
            return [_user(row) for row in rows]


def _user(row: UserRow) -> UserRecord:
    return UserRecord(
        id=row.id,
        username=row.username,
        password_hash=row.password_hash,
        role=Role(row.role),
        disabled=row.disabled,
        created_at=row.created_at,
    )


class SqlTraceRepo:
    """SQLAlchemy ``TraceRepo`` (D34, S45)."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def start(self, trace: TraceRecord) -> None:
        with self._sessions() as session:
            session.add(
                TraceRow(
                    id=trace.id,
                    run_id=trace.run_id,
                    message_id=trace.message_id,
                    ticket_id=trace.ticket_id,
                    status=trace.status,
                    started_at=trace.started_at,
                    finished_at=trace.finished_at,
                    tokens_in=trace.tokens_in,
                    tokens_out=trace.tokens_out,
                    model=trace.model,
                    outcome=trace.outcome,
                )
            )
            session.commit()

    def finish(  # noqa: PLR0913 - explicit repository API
        self,
        trace_id: str,
        *,
        status: str,
        finished_at: datetime,
        outcome: str | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        message_id: str | None = None,
        ticket_id: str | None = None,
    ) -> None:
        with self._sessions() as session:
            row = session.get(TraceRow, trace_id)
            if row is None:
                raise KeyError(trace_id)
            row.status = status
            row.finished_at = finished_at
            if outcome is not None:
                row.outcome = outcome
            if tokens_in is not None:
                row.tokens_in = tokens_in
            if tokens_out is not None:
                row.tokens_out = tokens_out
            if message_id is not None:
                row.message_id = message_id
            if ticket_id is not None:
                row.ticket_id = ticket_id
            session.commit()

    def add_span(self, span: TraceSpanRecord) -> None:
        with self._sessions() as session:
            session.add(
                TraceSpanRow(
                    id=span.id,
                    trace_id=span.trace_id,
                    seq=span.seq,
                    node=span.node,
                    started_at=span.started_at,
                    duration_ms=span.duration_ms,
                    status=span.status,
                    detail_json=dict(span.detail),
                )
            )
            session.commit()

    def get(self, trace_id: str) -> TraceRecord | None:
        with self._sessions() as session:
            row = session.get(TraceRow, trace_id)
            return _trace(row) if row is not None else None

    def by_run_id(self, run_id: str) -> TraceRecord | None:
        with self._sessions() as session:
            row = session.scalar(select(TraceRow).where(TraceRow.run_id == run_id))
            return _trace(row) if row is not None else None

    def list_traces(self, *, limit: int = 50) -> list[TraceRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(TraceRow).order_by(TraceRow.started_at.desc()).limit(limit)
            ).all()
            return [_trace(row) for row in rows]

    def spans(self, trace_id: str) -> list[TraceSpanRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(TraceSpanRow)
                .where(TraceSpanRow.trace_id == trace_id)
                .order_by(TraceSpanRow.seq)
            ).all()
            return [
                TraceSpanRecord(
                    id=row.id,
                    trace_id=row.trace_id,
                    seq=row.seq,
                    node=row.node,
                    started_at=row.started_at,
                    duration_ms=row.duration_ms,
                    status=row.status,
                    detail=dict(row.detail_json),
                )
                for row in rows
            ]


def _trace(row: TraceRow) -> TraceRecord:
    return TraceRecord(
        id=row.id,
        run_id=row.run_id,
        message_id=row.message_id,
        ticket_id=row.ticket_id,
        status=row.status,
        started_at=row.started_at,
        finished_at=row.finished_at,
        tokens_in=row.tokens_in,
        tokens_out=row.tokens_out,
        model=row.model,
        outcome=row.outcome,
    )


class SqlAutoSendLogRepo:
    """SQLAlchemy ``AutoSendLogRepo`` (rate limits, D27/D31)."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def add(self, entry: AutoSendLogRecord) -> None:
        with self._sessions() as session:
            session.add(
                AutoSendLogRow(
                    id=entry.id,
                    ts=entry.ts,
                    recipient_hash=entry.recipient_hash,
                    kind=entry.kind,
                    ticket_id=entry.ticket_id,
                )
            )
            session.commit()

    def count_since_any(self, kind: str, since: datetime) -> int:
        with self._sessions() as session:
            return int(
                session.scalar(
                    select(func.count())
                    .select_from(AutoSendLogRow)
                    .where(AutoSendLogRow.kind == kind, AutoSendLogRow.ts >= since)
                )
                or 0
            )

    def has_for_ticket(self, ticket_id: str, kind: str) -> bool:
        with self._sessions() as session:
            return (
                session.scalar(
                    select(AutoSendLogRow.id)
                    .where(AutoSendLogRow.ticket_id == ticket_id, AutoSendLogRow.kind == kind)
                    .limit(1)
                )
                is not None
            )

    def count_since(self, recipient_hash: str, kind: str, since: datetime) -> int:
        with self._sessions() as session:
            return int(
                session.scalar(
                    select(func.count())
                    .select_from(AutoSendLogRow)
                    .where(
                        AutoSendLogRow.recipient_hash == recipient_hash,
                        AutoSendLogRow.kind == kind,
                        AutoSendLogRow.ts >= since,
                    )
                )
                or 0
            )


class SqlEvalRepo:
    """SQLAlchemy ``EvalRepo`` (evaluation history)."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def create_run(self, run: EvalRunRecord) -> None:
        with self._sessions() as session:
            session.add(
                EvalRunRow(
                    id=run.id,
                    started_at=run.started_at,
                    model=run.model,
                    provider=run.provider,
                    summary_json=dict(run.summary),
                )
            )
            session.commit()

    def finish_run(self, run_id: str, summary: dict[str, Any]) -> None:
        with self._sessions() as session:
            row = session.get(EvalRunRow, run_id)
            if row is None:
                raise KeyError(run_id)
            row.summary_json = dict(summary)
            session.commit()

    def add_result(self, result: EvalResultRecord) -> None:
        with self._sessions() as session:
            session.add(
                EvalResultRow(
                    run_id=result.run_id,
                    scenario_id=result.scenario_id,
                    passed=result.passed,
                    detail_json=dict(result.detail),
                    latency_ms=result.latency_ms,
                )
            )
            session.commit()

    def list_runs(self, *, limit: int = 20) -> list[EvalRunRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(EvalRunRow).order_by(EvalRunRow.started_at.desc()).limit(limit)
            ).all()
            return [_eval_run(row) for row in rows]

    def get_run(self, run_id: str) -> EvalRunRecord | None:
        with self._sessions() as session:
            row = session.get(EvalRunRow, run_id)
            return _eval_run(row) if row is not None else None

    def results(self, run_id: str) -> list[EvalResultRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(EvalResultRow)
                .where(EvalResultRow.run_id == run_id)
                .order_by(EvalResultRow.scenario_id)
            ).all()
            return [
                EvalResultRecord(
                    run_id=row.run_id,
                    scenario_id=row.scenario_id,
                    passed=row.passed,
                    detail=dict(row.detail_json),
                    latency_ms=row.latency_ms,
                )
                for row in rows
            ]


def _eval_run(row: EvalRunRow) -> EvalRunRecord:
    return EvalRunRecord(
        id=row.id,
        started_at=row.started_at,
        model=row.model,
        provider=row.provider,
        summary=dict(row.summary_json),
    )
