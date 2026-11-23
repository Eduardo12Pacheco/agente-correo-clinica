"""Ticket number allocation and ticket repository (D21)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence.models import TicketRow
from clinic_email_agent.application.ports.repositories import TicketRecord
from clinic_email_agent.domain.enums import Priority, SlaState, TicketKind


def _ticket(row: TicketRow) -> TicketRecord:
    return TicketRecord(
        id=row.id,
        number=row.number,
        thread_id=row.thread_id,
        kind=TicketKind(row.kind),
        priority=Priority(row.priority),
        status=row.status,
        sla_due_at=row.sla_due_at,
        sla_state=SlaState(row.sla_state),
        first_response_at=row.first_response_at,
        created_at=row.created_at,
        assignee_id=row.assignee_id,
    )


class SqlTicketRepo:
    """SQLAlchemy ``TicketRepo`` with transactional gap-free numbering."""

    def __init__(self, sessions: sessionmaker[Session], engine: Engine) -> None:
        self._sessions = sessions
        self._engine = engine

    def allocate_number(self, year: int) -> int:
        connection = self._engine.raw_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("BEGIN IMMEDIATE")
                row = cursor.execute(
                    "SELECT last FROM ticket_seq WHERE year = ?", (year,)
                ).fetchone()
                nxt = int(row[0]) + 1 if row is not None else 1
                if row is None:
                    cursor.execute("INSERT INTO ticket_seq (year, last) VALUES (?, ?)", (year, nxt))
                else:
                    cursor.execute("UPDATE ticket_seq SET last = ? WHERE year = ?", (nxt, year))
                connection.commit()
                return nxt
            except BaseException:
                connection.rollback()
                raise
            finally:
                cursor.close()
        finally:
            connection.close()

    def create(self, ticket: TicketRecord) -> None:
        with self._sessions() as session:
            session.add(
                TicketRow(
                    id=ticket.id,
                    number=ticket.number,
                    thread_id=ticket.thread_id,
                    kind=ticket.kind.value,
                    priority=ticket.priority.value,
                    status=ticket.status,
                    sla_due_at=ticket.sla_due_at,
                    sla_state=ticket.sla_state.value,
                    first_response_at=ticket.first_response_at,
                    created_at=ticket.created_at,
                    assignee_id=ticket.assignee_id,
                )
            )
            session.commit()

    def by_number(self, number: str) -> TicketRecord | None:
        with self._sessions() as session:
            row = session.scalar(select(TicketRow).where(TicketRow.number == number))
            return _ticket(row) if row is not None else None

    def get(self, ticket_id: str) -> TicketRecord | None:
        with self._sessions() as session:
            row = session.get(TicketRow, ticket_id)
            return _ticket(row) if row is not None else None

    def set_sla(self, ticket_id: str, due_at: datetime, state: SlaState) -> None:
        with self._sessions() as session:
            row = session.get(TicketRow, ticket_id)
            if row is None:
                raise KeyError(ticket_id)
            row.sla_due_at = due_at
            row.sla_state = state.value
            session.commit()

    def mark_first_response(self, ticket_id: str, at: datetime) -> None:
        with self._sessions() as session:
            row = session.get(TicketRow, ticket_id)
            if row is None:
                raise KeyError(ticket_id)
            row.first_response_at = at
            session.commit()

    def list_open(self) -> list[TicketRecord]:
        with self._sessions() as session:
            rows = session.scalars(
                select(TicketRow).where(TicketRow.status == "open").order_by(TicketRow.created_at)
            ).all()
            return [_ticket(row) for row in rows]

    def open_for_thread(self, thread_id: str) -> TicketRecord | None:
        with self._sessions() as session:
            row = session.scalar(
                select(TicketRow)
                .where(TicketRow.thread_id == thread_id, TicketRow.status == "open")
                .order_by(TicketRow.created_at.desc())
            )
            return _ticket(row) if row is not None else None

    def reopen(self, ticket_id: str) -> None:
        with self._sessions() as session:
            row = session.get(TicketRow, ticket_id)
            if row is None:
                raise KeyError(ticket_id)
            row.status = "open"
            session.commit()

    def set_classification(self, ticket_id: str, *, kind: TicketKind, priority: Priority) -> None:
        with self._sessions() as session:
            row = session.get(TicketRow, ticket_id)
            if row is None:
                raise KeyError(ticket_id)
            row.kind = kind.value
            row.priority = priority.value
            session.commit()
