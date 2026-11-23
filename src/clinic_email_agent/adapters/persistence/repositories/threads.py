"""Thread repository."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import ThreadRow
from clinic_email_agent.application.ports.repositories import ThreadRecord
from clinic_email_agent.domain.enums import ThreadStatus


def _thread(row: ThreadRow) -> ThreadRecord:
    return ThreadRecord(
        id=row.id,
        subject_norm=row.subject_norm,
        status=ThreadStatus(row.status),
        owner_user_id=row.owner_user_id,
        patient_id=row.patient_id,
        participants=list(row.participants_json),
        last_message_at=row.last_message_at,
        created_at=row.created_at,
        verification_attempts=row.verification_attempts,
        locked_until=row.locked_until,
    )


class SqlThreadRepo:
    """SQLAlchemy ``ThreadRepo``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def get(self, thread_id: str) -> ThreadRecord | None:
        with self._sessions() as session:
            row = session.get(ThreadRow, thread_id)
            return _thread(row) if row is not None else None

    def create(self, thread: ThreadRecord) -> None:
        with self._sessions() as session:
            session.add(
                ThreadRow(
                    id=thread.id,
                    subject_norm=thread.subject_norm,
                    status=thread.status.value,
                    owner_user_id=thread.owner_user_id,
                    patient_id=thread.patient_id,
                    participants_json=list(thread.participants),
                    last_message_at=thread.last_message_at,
                    created_at=thread.created_at,
                    verification_attempts=thread.verification_attempts,
                    locked_until=thread.locked_until,
                )
            )
            session.commit()

    def set_status(
        self, thread_id: str, status: ThreadStatus, *, owner_user_id: str | None = None
    ) -> None:
        with self._sessions() as session:
            row = session.get(ThreadRow, thread_id)
            if row is None:
                raise KeyError(thread_id)
            row.status = status.value
            if owner_user_id is not None:
                row.owner_user_id = owner_user_id
            session.commit()

    def touch(self, thread_id: str, *, last_message_at: datetime, participant: str) -> None:
        with self._sessions() as session:
            row = session.get(ThreadRow, thread_id)
            if row is None:
                raise KeyError(thread_id)
            row.last_message_at = last_message_at
            participants = list(row.participants_json)
            if participant and participant not in participants:
                participants.append(participant)
            row.participants_json = participants
            session.commit()

    def set_patient(self, thread_id: str, patient_id: str | None) -> None:
        with self._sessions() as session:
            row = session.get(ThreadRow, thread_id)
            if row is None:
                raise KeyError(thread_id)
            row.patient_id = patient_id
            session.commit()

    def increment_attempts(self, thread_id: str) -> int:
        with self._sessions() as session:
            row = session.get(ThreadRow, thread_id)
            if row is None:
                raise KeyError(thread_id)
            row.verification_attempts += 1
            session.commit()
            return row.verification_attempts

    def lock_until(self, thread_id: str, until: datetime) -> None:
        with self._sessions() as session:
            row = session.get(ThreadRow, thread_id)
            if row is None:
                raise KeyError(thread_id)
            row.locked_until = until
            row.status = ThreadStatus.LOCKED.value
            session.commit()

    def list(
        self,
        *,
        status: ThreadStatus | None = None,
        cursor: datetime | None = None,
        limit: int = 50,
    ) -> list[ThreadRecord]:
        statement = select(ThreadRow).order_by(ThreadRow.last_message_at.desc()).limit(limit)
        if status is not None:
            statement = statement.where(ThreadRow.status == status.value)
        if cursor is not None:
            statement = statement.where(ThreadRow.last_message_at < cursor)
        with self._sessions() as session:
            rows = session.scalars(statement).all()
            return [_thread(row) for row in rows]
