"""Draft, revision and analysis repositories."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import (
    AnalysisRow,
    DraftRevisionRow,
    DraftRow,
)
from clinic_email_agent.application.ports.repositories import (
    AnalysisRecord,
    CitationRecord,
    DraftRecord,
    DraftRevisionRecord,
    ProposedActionRecord,
)
from clinic_email_agent.domain.enums import (
    ActionKind,
    DraftStatus,
    RiskFlag,
)


def _draft(row: DraftRow) -> DraftRecord:
    return DraftRecord(
        id=row.id,
        thread_id=row.thread_id,
        ticket_id=row.ticket_id,
        message_id=row.message_id,
        status=DraftStatus(row.status),
        subject=row.subject,
        body_text=row.body_text,
        citations=[CitationRecord.model_validate(item) for item in row.citations_json],
        proposed_actions=[
            ProposedActionRecord.model_validate(item) for item in row.proposed_actions_json
        ],
        policy=dict(row.policy_json),
        flags=[RiskFlag(item) for item in row.flags_json],
        confidence=row.confidence,
        created_at=row.created_at,
        decided_at=row.decided_at,
        decided_by=row.decided_by,
        graph_thread_id=row.graph_thread_id,
        action_results=list(row.action_results_json),
    )


def _revision(row: DraftRevisionRow) -> DraftRevisionRecord:
    return DraftRevisionRecord(
        id=row.id,
        draft_id=row.draft_id,
        rev=row.rev,
        author_kind=row.author_kind,
        user_id=row.user_id,
        body_text=row.body_text,
        subject=row.subject,
        diff=dict(row.diff_json),
        diff_stats=dict(row.diff_stats_json),
        created_at=row.created_at,
    )


class SqlDraftRepo:
    """SQLAlchemy ``DraftRepo``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def create(self, draft: DraftRecord) -> None:
        with self._sessions() as session:
            session.add(
                DraftRow(
                    id=draft.id,
                    thread_id=draft.thread_id,
                    ticket_id=draft.ticket_id,
                    message_id=draft.message_id,
                    status=draft.status.value,
                    subject=draft.subject,
                    body_text=draft.body_text,
                    citations_json=[item.model_dump(mode="json") for item in draft.citations],
                    proposed_actions_json=[
                        item.model_dump(mode="json") for item in draft.proposed_actions
                    ],
                    policy_json=dict(draft.policy),
                    flags_json=[flag.value for flag in draft.flags],
                    confidence=draft.confidence,
                    created_at=draft.created_at,
                    decided_at=draft.decided_at,
                    decided_by=draft.decided_by,
                    graph_thread_id=draft.graph_thread_id,
                    action_results_json=list(draft.action_results),
                )
            )
            session.commit()

    def get(self, draft_id: str) -> DraftRecord | None:
        with self._sessions() as session:
            row = session.get(DraftRow, draft_id)
            return _draft(row) if row is not None else None

    def set_status(
        self,
        draft_id: str,
        status: DraftStatus,
        *,
        decided_by: str | None = None,
        decided_at: datetime | None = None,
    ) -> None:
        with self._sessions() as session:
            row = session.get(DraftRow, draft_id)
            if row is None:
                raise KeyError(draft_id)
            row.status = status.value
            if decided_by is not None:
                row.decided_by = decided_by
            if decided_at is not None:
                row.decided_at = decided_at
            session.commit()

    def add_revision(self, revision: DraftRevisionRecord) -> None:
        with self._sessions() as session:
            session.add(
                DraftRevisionRow(
                    id=revision.id,
                    draft_id=revision.draft_id,
                    rev=revision.rev,
                    author_kind=revision.author_kind,
                    user_id=revision.user_id,
                    body_text=revision.body_text,
                    subject=revision.subject,
                    diff_json=dict(revision.diff),
                    diff_stats_json=dict(revision.diff_stats),
                    created_at=revision.created_at,
                )
            )
            session.commit()

    def revisions(self, draft_id: str) -> list[DraftRevisionRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(DraftRevisionRow)
                .where(DraftRevisionRow.draft_id == draft_id)
                .order_by(DraftRevisionRow.rev)
            ).all()
            return [_revision(row) for row in rows]

    def next_revision(self, draft_id: str) -> int:
        revisions = self.revisions(draft_id)
        return max((item.rev for item in revisions), default=-1) + 1

    def set_content(self, draft_id: str, *, subject: str, body_text: str) -> None:
        with self._sessions() as session:
            row = session.get(DraftRow, draft_id)
            if row is None:
                raise KeyError(draft_id)
            row.subject = subject
            row.body_text = body_text
            session.commit()

    def set_action_results(self, draft_id: str, results: list[dict[str, Any]]) -> None:
        with self._sessions() as session:
            row = session.get(DraftRow, draft_id)
            if row is None:
                raise KeyError(draft_id)
            row.action_results_json = list(results)
            session.commit()

    def supersede_older(self, thread_id: str, keep_id: str) -> int:
        with self._sessions() as session:
            result = session.execute(
                update(DraftRow)
                .where(
                    DraftRow.thread_id == thread_id,
                    DraftRow.id != keep_id,
                    DraftRow.status == DraftStatus.PENDING.value,
                )
                .values(status=DraftStatus.SUPERSEDED.value)
            )
            session.commit()
            return int(getattr(result, "rowcount", 0) or 0)

    def list(
        self,
        *,
        status: DraftStatus | None = None,
        flag: RiskFlag | None = None,
        cursor: datetime | None = None,
        limit: int = 50,
    ) -> list[DraftRecord]:
        statement = select(DraftRow).order_by(DraftRow.created_at.desc())
        if status is not None:
            statement = statement.where(DraftRow.status == status.value)
        if cursor is not None:
            statement = statement.where(DraftRow.created_at < cursor)
        with self._sessions() as session:
            rows = session.scalars(statement).all()
            drafts = [_draft(row) for row in rows]
        if flag is not None:
            drafts = [draft for draft in drafts if flag in draft.flags]
        return drafts[:limit]

    def by_graph_thread_id(self, graph_thread_id: str) -> DraftRecord | None:
        with self._sessions() as session:
            row = session.scalar(
                select(DraftRow).where(DraftRow.graph_thread_id == graph_thread_id)
            )
            return _draft(row) if row is not None else None

    def set_graph_thread_id(self, draft_id: str, graph_thread_id: str) -> None:
        with self._sessions() as session:
            row = session.get(DraftRow, draft_id)
            if row is None:
                raise KeyError(draft_id)
            row.graph_thread_id = graph_thread_id
            session.commit()


def _analysis(row: AnalysisRow) -> AnalysisRecord:
    return AnalysisRecord(
        id=row.id,
        message_id=row.message_id,
        language=row.language,
        category=row.category,
        intent=row.intent,
        intent_confidence=row.intent_confidence,
        intent_source=row.intent_source,
        risk_flags=[RiskFlag(item) for item in row.risk_flags_json],
        security=dict(row.security_json),
        entities=dict(row.entities_json),
        identity=dict(row.identity_json),
        policy=dict(row.policy_json),
        created_at=row.created_at,
    )


class SqlAnalysisRepo:
    """SQLAlchemy ``AnalysisRepo``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def create(self, analysis: AnalysisRecord) -> None:
        with self._sessions() as session:
            session.add(
                AnalysisRow(
                    id=analysis.id,
                    message_id=analysis.message_id,
                    language=analysis.language,
                    category=analysis.category,
                    intent=analysis.intent,
                    intent_confidence=analysis.intent_confidence,
                    intent_source=analysis.intent_source,
                    risk_flags_json=[flag.value for flag in analysis.risk_flags],
                    security_json=dict(analysis.security),
                    entities_json=dict(analysis.entities),
                    identity_json=dict(analysis.identity),
                    policy_json=dict(analysis.policy),
                    created_at=analysis.created_at,
                )
            )
            session.commit()

    def by_message_id(self, message_id: str) -> AnalysisRecord | None:
        with self._sessions() as session:
            row = session.scalar(
                select(AnalysisRow)
                .where(AnalysisRow.message_id == message_id)
                .order_by(AnalysisRow.created_at.desc())
            )
            return _analysis(row) if row is not None else None


__all__ = ["ActionKind", "SqlAnalysisRepo", "SqlDraftRepo"]
