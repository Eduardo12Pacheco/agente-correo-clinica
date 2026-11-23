"""Mail message and mail account repositories."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import (
    MailAccountRow,
    MailMessageRow,
    MailSyncStateRow,
    PatientRow,
    ProcessedIdRow,
)
from clinic_email_agent.application.ports.repositories import (
    AccountRecord,
    MessageRecord,
    SyncStateRecord,
)
from clinic_email_agent.domain.errors import AlreadyProcessed


def _normalise_message_id(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip().strip("<>").lower()


def _message(row: MailMessageRow) -> MessageRecord:
    return MessageRecord(
        id=row.id,
        account_id=row.account_id,
        folder=row.folder,
        uid=row.uid,
        direction=row.direction,
        kind=row.kind,
        message_id_header=row.message_id_header,
        in_reply_to=row.in_reply_to,
        references=list(row.references_json),
        from_addr=row.from_addr,
        to=list(row.to_json),
        cc=list(row.cc_json),
        subject=row.subject,
        date=row.date,
        received_at=row.received_at,
        raw_sha256=row.raw_sha256,
        size=row.size,
        flags=list(row.flags_json),
        thread_id=row.thread_id,
        ticket_id=row.ticket_id,
        category=row.category,
        status=row.status,
        attempts=row.attempts,
        error=row.error,
        draft_id=row.draft_id,
    )


class SqlMessageRepo:
    """SQLAlchemy ``MessageRepo`` with idempotent ingestion guards (S6)."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def add(self, message: MessageRecord) -> None:
        with self._sessions() as session:
            session.add(
                MailMessageRow(
                    id=message.id,
                    account_id=message.account_id,
                    folder=message.folder,
                    uid=message.uid,
                    direction=message.direction,
                    kind=message.kind,
                    message_id_header=message.message_id_header,
                    in_reply_to=message.in_reply_to,
                    references_json=list(message.references),
                    from_addr=message.from_addr,
                    to_json=list(message.to),
                    cc_json=list(message.cc),
                    subject=message.subject,
                    date=message.date,
                    received_at=message.received_at,
                    raw_sha256=message.raw_sha256,
                    size=message.size,
                    flags_json=list(message.flags),
                    thread_id=message.thread_id,
                    ticket_id=message.ticket_id,
                    category=message.category,
                    status=message.status,
                    attempts=message.attempts,
                    error=message.error,
                    draft_id=message.draft_id,
                )
            )
            session.commit()

    def by_id(self, message_id: str) -> MessageRecord | None:
        with self._sessions() as session:
            row = session.get(MailMessageRow, message_id)
            return _message(row) if row is not None else None

    def by_message_id_header(self, value: str) -> MessageRecord | None:
        normalised = _normalise_message_id(value)
        if normalised is None:
            return None
        with self._sessions() as session:
            rows = session.scalars(
                select(MailMessageRow)
                .where(MailMessageRow.message_id_header.is_not(None))
                .order_by(MailMessageRow.received_at)
            ).all()
            for row in rows:
                if _normalise_message_id(row.message_id_header) == normalised:
                    return _message(row)
            return None

    def list_for_thread(self, thread_id: str) -> list[MessageRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(MailMessageRow)
                .where(MailMessageRow.thread_id == thread_id)
                .order_by(MailMessageRow.received_at, MailMessageRow.uid)
            ).all()
            return [_message(row) for row in rows]

    def mark_status(
        self,
        message_id: str,
        status: str,
        *,
        error: str | None = None,
        attempts: int | None = None,
        draft_id: str | None = None,
    ) -> None:
        with self._sessions() as session:
            row = session.get(MailMessageRow, message_id)
            if row is None:
                raise KeyError(message_id)
            row.status = status
            if error is not None:
                row.error = error
            if attempts is not None:
                row.attempts = attempts
            if draft_id is not None:
                row.draft_id = draft_id
            session.commit()

    def link(
        self,
        message_id: str,
        *,
        thread_id: str | None = None,
        ticket_id: str | None = None,
        category: str | None = None,
    ) -> None:
        with self._sessions() as session:
            row = session.get(MailMessageRow, message_id)
            if row is None:
                raise KeyError(message_id)
            if thread_id is not None:
                row.thread_id = thread_id
            if ticket_id is not None:
                row.ticket_id = ticket_id
            if category is not None:
                row.category = category
            session.commit()

    def move(self, message_id: str, folder: str) -> None:
        with self._sessions() as session:
            row = session.get(MailMessageRow, message_id)
            if row is None:
                raise KeyError(message_id)
            row.folder = folder
            session.commit()

    def by_raw_sha256(self, digest: str) -> MessageRecord | None:
        with self._sessions() as session:
            row = session.scalar(
                select(MailMessageRow)
                .where(MailMessageRow.raw_sha256 == digest)
                .order_by(MailMessageRow.received_at.desc())
            )
            return _message(row) if row is not None else None

    def by_uid(
        self, account_id: str, uid: int, *, folder: str | None = None
    ) -> MessageRecord | None:
        with self._sessions() as session:
            statement = select(MailMessageRow).where(
                MailMessageRow.account_id == account_id,
                MailMessageRow.uid == uid,
            )
            if folder is not None:
                row = session.scalar(statement.where(MailMessageRow.folder == folder))
                if row is not None:
                    return _message(row)
            row = session.scalar(statement.order_by(MailMessageRow.received_at.desc()))
            return _message(row) if row is not None else None

    def list_folder(
        self,
        account_id: str,
        folder: str,
        *,
        since_uid: int | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[MessageRecord]:
        """Return the messages of one folder ordered by uid (S1)."""
        with self._sessions() as session:
            statement = select(MailMessageRow).where(
                MailMessageRow.account_id == account_id,
                MailMessageRow.folder == folder,
                MailMessageRow.uid > (since_uid or 0),
            )
            if since is not None:
                statement = statement.where(MailMessageRow.received_at >= since)
            rows = session.scalars(statement.order_by(MailMessageRow.uid).limit(limit)).all()
            return [_message(row) for row in rows]

    def set_flags(self, message_id: str, flags: list[str]) -> None:
        with self._sessions() as session:
            row = session.get(MailMessageRow, message_id)
            if row is None:
                raise KeyError(message_id)
            row.flags_json = sorted(set(flags))
            session.commit()

    def set_location(self, message_id: str, *, folder: str, uid: int) -> None:
        with self._sessions() as session:
            row = session.get(MailMessageRow, message_id)
            if row is None:
                raise KeyError(message_id)
            row.folder = folder
            row.uid = uid
            session.commit()

    def mark_attempt(self, message_id: str, *, error: str) -> int:
        with self._sessions() as session:
            row = session.get(MailMessageRow, message_id)
            if row is None:
                raise KeyError(message_id)
            row.attempts += 1
            row.error = error
            row.status = "failed"
            session.commit()
            return row.attempts

    def mark_processed(self, account_id: str, key: str) -> None:
        with self._sessions() as session:
            try:
                session.add(ProcessedIdRow(account_id=account_id, key=key))
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise AlreadyProcessed(f"{account_id}:{key}") from exc

    def is_processed(self, account_id: str, key: str) -> bool:
        with self._sessions() as session:
            return session.get(ProcessedIdRow, (account_id, key)) is not None

    def anonymise_patient_mail(self, patient_id: str, *, replacement_email: str) -> list[str]:
        hashes: list[str] = []
        with self._sessions() as session:
            patient = session.get(PatientRow, patient_id)
            if patient is None:
                return []
            address = patient.email.lower()
            rows = session.scalars(select(MailMessageRow)).all()
            for row in rows:
                changed = False
                if row.from_addr.lower() == address:
                    row.from_addr = replacement_email
                    changed = True
                if any(item.lower() == address for item in row.to_json):
                    row.to_json = [
                        replacement_email if item.lower() == address else item
                        for item in row.to_json
                    ]
                    changed = True
                if any(item.lower() == address for item in row.cc_json):
                    row.cc_json = [
                        replacement_email if item.lower() == address else item
                        for item in row.cc_json
                    ]
                    changed = True
                if changed and row.raw_sha256 and row.raw_sha256 not in hashes:
                    hashes.append(row.raw_sha256)
            session.commit()
        return hashes

    def count_for_patient(self, patient_id: str) -> int:
        with self._sessions() as session:
            patient = session.get(PatientRow, patient_id)
            if patient is None:
                return 0
            address = patient.email.lower()
            rows = session.scalars(select(MailMessageRow)).all()
            return sum(
                1
                for row in rows
                if row.from_addr.lower() == address
                or any(item.lower() == address for item in row.to_json)
                or any(item.lower() == address for item in row.cc_json)
            )

    def raw_hashes_for_patient(self, patient_id: str) -> list[str]:
        with self._sessions() as session:
            patient = session.get(PatientRow, patient_id)
            if patient is None:
                return []
            address = patient.email.lower()
            rows = session.scalars(select(MailMessageRow)).all()
            hashes: list[str] = []
            for row in rows:
                related = (
                    row.from_addr.lower() == address
                    or any(item.lower() == address for item in row.to_json)
                    or any(item.lower() == address for item in row.cc_json)
                )
                if related and row.raw_sha256 and row.raw_sha256 not in hashes:
                    hashes.append(row.raw_sha256)
            return hashes


def _account(row: MailAccountRow) -> AccountRecord:
    return AccountRecord(
        id=row.id,
        name=row.name,
        kind=row.kind,
        imap_host=row.imap_host,
        imap_port=row.imap_port,
        imap_security=row.imap_security,
        smtp_host=row.smtp_host,
        smtp_port=row.smtp_port,
        smtp_security=row.smtp_security,
        username=row.username,
        auth_mode=row.auth_mode,
        verify_certs=row.verify_certs,
        folders=dict(row.folders_json),
        enabled=row.enabled,
        auto_send_enabled=row.auto_send_enabled,
    )


class SqlAccountRepo:
    """SQLAlchemy ``AccountRepo`` (never stores secrets)."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def list(self) -> list[AccountRecord]:
        with self._sessions() as session:
            rows = session.scalars(select(MailAccountRow).order_by(MailAccountRow.id)).all()
            return [_account(row) for row in rows]

    def get(self, account_id: str) -> AccountRecord | None:
        with self._sessions() as session:
            row = session.get(MailAccountRow, account_id)
            return _account(row) if row is not None else None

    def upsert(self, account: AccountRecord) -> None:
        with self._sessions() as session:
            row = session.get(MailAccountRow, account.id)
            if row is None:
                row = MailAccountRow(id=account.id)
                session.add(row)
            row.name = account.name
            row.kind = account.kind
            row.imap_host = account.imap_host
            row.imap_port = account.imap_port
            row.imap_security = account.imap_security
            row.smtp_host = account.smtp_host
            row.smtp_port = account.smtp_port
            row.smtp_security = account.smtp_security
            row.username = account.username
            row.auth_mode = account.auth_mode
            row.verify_certs = account.verify_certs
            row.folders_json = dict(account.folders)
            row.enabled = account.enabled
            row.auto_send_enabled = account.auto_send_enabled
            session.commit()

    def delete(self, account_id: str) -> bool:
        with self._sessions() as session:
            result = session.execute(delete(MailAccountRow).where(MailAccountRow.id == account_id))
            session.commit()
            return bool(getattr(result, "rowcount", 0))

    def get_sync_state(self, account_id: str, folder: str) -> SyncStateRecord | None:
        with self._sessions() as session:
            row = session.get(MailSyncStateRow, (account_id, folder))
            if row is None:
                return None
            return SyncStateRecord(
                account_id=row.account_id,
                folder=row.folder,
                uidvalidity=row.uidvalidity,
                last_uid=row.last_uid,
                updated_at=row.updated_at,
            )

    def set_sync_state(self, state: SyncStateRecord) -> None:
        with self._sessions() as session:
            row = session.get(MailSyncStateRow, (state.account_id, state.folder))
            if row is None:
                row = MailSyncStateRow(account_id=state.account_id, folder=state.folder)
                session.add(row)
            row.uidvalidity = state.uidvalidity
            row.last_uid = state.last_uid
            row.updated_at = state.updated_at
            session.commit()


def count_messages(session: Session, **filters: Any) -> int:
    """Small helper used by tests and the status endpoint."""
    statement = select(func.count()).select_from(MailMessageRow)
    for key, value in filters.items():
        statement = statement.where(getattr(MailMessageRow, key) == value)
    return int(session.scalar(statement) or 0)
