"""Built-in simulator sender (S2, T13).

A sent message is stored twice: in the recipient persona mailbox (so the
``/simulador`` UI can read it) and in the clinic ``Enviados`` folder. The raw
bytes are content-addressed in the raw store, exactly like inbound mail.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from clinic_email_agent.adapters.mail.message_builder import build_rfc5322
from clinic_email_agent.application.ports.mail import (
    OutgoingMessage,
    SenderHealth,
    SendReceipt,
)
from clinic_email_agent.application.ports.rawstore import RawStorePort
from clinic_email_agent.application.ports.repositories import MessageRecord, MessageRepo
from clinic_email_agent.domain.clock import Clock


class SimulatorSender:
    """``SenderPort`` that writes to the SQLite simulator mailboxes."""

    def __init__(
        self,
        *,
        messages: MessageRepo,
        raw_store: RawStorePort,
        clock: Clock,
        clinic_account_id: str = "sim",
    ) -> None:
        self._messages = messages
        self._raw_store = raw_store
        self._clock = clock
        self._clinic_account_id = clinic_account_id

    def send(self, message: OutgoingMessage) -> SendReceipt:
        now = self._clock.now()
        raw, message_id = build_rfc5322(message, now=now)
        digest = self._raw_store.put(raw)
        self._store(message, message_id=message_id, raw=raw, digest=digest, now=now)
        return SendReceipt(message_id=message_id, sent_at=now, raw_sha256=digest)

    def health(self) -> SenderHealth:
        return SenderHealth(ok=True, detail="built-in simulator", provider="simulator")

    def _store(
        self,
        message: OutgoingMessage,
        *,
        message_id: str,
        raw: bytes,
        digest: str,
        now: datetime,
    ) -> None:
        for recipient in message.to:
            self._messages.add(
                MessageRecord(
                    id=str(uuid.uuid4()),
                    account_id=f"persona:{recipient.lower()}",
                    folder="INBOX",
                    uid=0,
                    direction="out",
                    kind=message.kind,
                    message_id_header=message_id,
                    in_reply_to=message.in_reply_to,
                    references=list(message.references),
                    from_addr=message.from_addr,
                    to=list(message.to),
                    cc=list(message.cc),
                    subject=message.subject,
                    date=now,
                    received_at=now,
                    raw_sha256=digest,
                    size=len(raw),
                )
            )
        self._messages.add(
            MessageRecord(
                id=str(uuid.uuid4()),
                account_id=self._clinic_account_id,
                folder="Enviados",
                uid=0,
                direction="out",
                kind=message.kind,
                message_id_header=message_id,
                in_reply_to=message.in_reply_to,
                references=list(message.references),
                from_addr=message.from_addr,
                to=list(message.to),
                cc=list(message.cc),
                subject=message.subject,
                date=now,
                received_at=now,
                raw_sha256=digest,
                size=len(raw),
            )
        )


__all__ = ["SimulatorSender"]
