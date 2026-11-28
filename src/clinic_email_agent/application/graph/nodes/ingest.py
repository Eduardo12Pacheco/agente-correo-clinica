"""Ingest: idempotency guard and the inbound ``mail_messages`` row (S6)."""

from __future__ import annotations

import uuid
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.repositories import MessageRecord
from clinic_email_agent.domain.clock import CLINIC_TZ


def _headers(raw: bytes) -> tuple[str | None, str, str, list[str], Any]:
    message = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
    message_id = message.get("Message-ID")
    from_ = getaddresses([str(message.get("From", ""))])
    to = [addr for _name, addr in getaddresses([str(message.get("To", ""))]) if addr]
    raw_date = message.get("Date")
    try:
        date = parsedate_to_datetime(str(raw_date)) if raw_date else None
    except (TypeError, ValueError):
        date = None
    sender = from_[0][1] if from_ else ""
    return (
        str(message_id).strip() if message_id else None,
        sender,
        str(message.get("Subject", "")),
        to,
        date,
    )


def _announce_received(  # noqa: PLR0913, PLR0917 - explicit audit context
    deps: GraphDeps,
    state: MailState,
    message: MessageRecord,
    account: str,
    digest: str,
    received_at: Any,
) -> None:
    """Audit and publish ``mail.received`` once per ingested message."""
    deps.audit.append(
        f"agent:{state['run_id']}",
        "mail.received",
        "message",
        message.id,
        {"account_id": account, "raw_sha256": digest, "size": message.size},
        ts=received_at,
    )
    deps.events.publish(
        "mail.received",
        {"message_id": message.id, "account_id": account, "raw_sha256": digest},
    )


def _received_at(state: MailState, deps: GraphDeps) -> datetime:
    """Mailbox delivery time of the message being processed (falls back to now)."""
    raw = state.get("received_at")
    if raw:
        try:
            value = datetime.fromisoformat(str(raw))
        except ValueError:
            value = deps.clock.now()
        return value if value.tzinfo is not None else value.replace(tzinfo=CLINIC_TZ)
    return deps.clock.now()


def make(deps: GraphDeps) -> NodeFn:
    """Build the ingest node."""

    def node(state: MailState) -> dict[str, Any]:
        account = state.get("account_id") or deps.settings.clinic_account_id
        digest = state["raw_sha256"]
        released = bool((state.get("settings") or {}).get("released_from_quarantine"))
        if not released and deps.messages.is_processed(account, f"raw:{digest}"):
            return {"duplicate": True, "outcome": {"status": "duplicate"}}
        received_at = _received_at(state, deps)
        raw = deps.raw_store.get(digest)
        message_id, sender, subject, to, parsed_date = _headers(raw)
        if message_id:
            existing = deps.messages.by_message_id_header(message_id)
            if existing is not None and released:
                return {
                    "message_id": existing.id,
                    "duplicate": False,
                    "received_at": received_at.isoformat(),
                }
            if existing is not None and existing.status != "failed":
                already_processed = deps.messages.is_processed(account, f"raw:{digest}")
                if existing.status != "received" or already_processed:
                    return {"duplicate": True, "outcome": {"status": "duplicate"}}
                # A mailbox delivery already stored the row: reuse it so the
                # simulator and the ingestion service share one message record.
                _announce_received(deps, state, existing, account, digest, received_at)
                return {
                    "message_id": existing.id,
                    "duplicate": False,
                    "received_at": received_at.isoformat(),
                }
            if existing is not None:
                return {
                    "message_id": existing.id,
                    "duplicate": False,
                    "received_at": received_at.isoformat(),
                }
        date = parsed_date or received_at
        if date.tzinfo is None or date.utcoffset() is None:
            date = date.replace(tzinfo=CLINIC_TZ)
        message = MessageRecord(
            id=str(uuid.uuid4()),
            account_id=account,
            folder="INBOX",
            uid=0,
            direction="in",
            message_id_header=message_id,
            from_addr=sender,
            to=to,
            subject=subject,
            date=date,
            received_at=received_at,
            raw_sha256=digest,
            size=len(raw),
            status="received",
        )
        deps.messages.add(message)
        _announce_received(deps, state, message, account, digest, received_at)
        return {
            "message_id": message.id,
            "duplicate": False,
            "received_at": received_at.isoformat(),
        }

    return node


__all__ = ["make"]
