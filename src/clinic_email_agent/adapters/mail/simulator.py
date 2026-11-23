"""Built-in simulator sender (S2, T13).

A sent message is stored twice: in the recipient persona mailbox (so the
``/simulador`` UI can read it) and in the clinic ``Enviados`` folder. The raw
bytes are content-addressed in the raw store, exactly like inbound mail.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from typing import Literal

from clinic_email_agent.adapters.mail.message_builder import build_rfc5322
from clinic_email_agent.application.ports.mail import (
    MailboxCapabilities,
    MailboxStatus,
    MessageRef,
    OutgoingMessage,
    RawMessage,
    SenderHealth,
    SendReceipt,
)
from clinic_email_agent.application.ports.rawstore import RawStorePort
from clinic_email_agent.application.ports.repositories import (
    AccountRepo,
    MessageRecord,
    MessageRepo,
    SyncStateRecord,
)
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
        accounts: AccountRepo | None = None,
    ) -> None:
        self._messages = messages
        self._raw_store = raw_store
        self._clock = clock
        self._clinic_account_id = clinic_account_id
        self._accounts = accounts

    def send(self, message: OutgoingMessage) -> SendReceipt:
        now = self._clock.now()
        raw, message_id = build_rfc5322(message, now=now)
        digest = self._raw_store.put(raw)
        self._store(message, message_id=message_id, raw=raw, digest=digest, now=now)
        return SendReceipt(message_id=message_id, sent_at=now, raw_sha256=digest)

    def health(self) -> SenderHealth:
        return SenderHealth(ok=True, detail="built-in simulator", provider="simulator")

    def _next_outgoing_uid(self, account_id: str, folder: str) -> int:
        existing = self._messages.list_folder(account_id, folder, limit=10_000)
        uid = max((item.uid for item in existing), default=0) + 1
        if self._accounts is not None and self._accounts.get(account_id) is not None:
            key = f"__uid__:{folder}"
            state = self._accounts.get_sync_state(account_id, key)
            self._accounts.set_sync_state(
                SyncStateRecord(
                    account_id=account_id,
                    folder=key,
                    uidvalidity=state.uidvalidity if state else 1,
                    last_uid=max(state.last_uid if state else 0, uid),
                    updated_at=self._clock.now(),
                )
            )
        return uid

    def _thread_id(self, message: OutgoingMessage) -> str | None:
        """Resolve the thread of a reply from the message it answers (S15)."""
        if not message.in_reply_to:
            return None
        original = self._messages.by_message_id_header(message.in_reply_to)
        return original.thread_id if original is not None else None

    def _store(
        self,
        message: OutgoingMessage,
        *,
        message_id: str,
        raw: bytes,
        digest: str,
        now: datetime,
    ) -> None:
        thread_id = self._thread_id(message)
        for recipient in message.to:
            account_id = f"persona:{recipient.lower()}"
            self._messages.add(
                MessageRecord(
                    id=str(uuid.uuid4()),
                    account_id=account_id,
                    folder="INBOX",
                    uid=self._next_outgoing_uid(account_id, "INBOX"),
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
                    thread_id=thread_id,
                )
            )
        self._messages.add(
            MessageRecord(
                id=str(uuid.uuid4()),
                account_id=self._clinic_account_id,
                folder="Enviados",
                uid=self._next_outgoing_uid(self._clinic_account_id, "Enviados"),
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


__all__ = [
    "SimulatorMailbox",
    "SimulatorSender",
    "notify_simulator",
    "simulator_event",
]


_SIMULATOR_FOLDERS = ("INBOX", "Procesados", "Cuarentena", "Automaticos", "Enviados")
_EVENT_LOCK = threading.Lock()
_EVENTS: dict[str, threading.Event] = {}
_UID_LOCK = threading.Lock()


def simulator_event(account_id: str) -> threading.Event:
    """Return the process-wide wake-up event of a simulator account."""
    with _EVENT_LOCK:
        event = _EVENTS.get(account_id)
        if event is None:
            event = threading.Event()
            _EVENTS[account_id] = event
        return event


def notify_simulator(account_id: str) -> None:
    """Wake a watcher blocked on ``SimulatorMailbox.watch``."""
    simulator_event(account_id).set()


class SimulatorMailbox:
    """``MailboxPort`` over the SQLite ``mail_messages`` simulator store (S2).

    Uids are allocated per ``(account, folder)`` and persisted in
    ``mail_sync_state`` so they survive a restart, mirroring an IMAP UIDVALIDITY
    of ``1``.
    """

    def __init__(
        self,
        *,
        account_id: str,
        messages: MessageRepo,
        accounts: AccountRepo,
        raw_store: RawStorePort,
        clock: Clock,
    ) -> None:
        self.account_id = account_id
        self._messages = messages
        self._accounts = accounts
        self._raw_store = raw_store
        self._clock = clock
        self._connected = False
        self._last_ok: datetime | None = None
        self._last_error: str | None = None
        self._uid_lock = _UID_LOCK

    # -------------------------------------------------------------- helpers
    def _allocate_uid(self, folder: str, *, current_uid: int = 0) -> int:
        # ``mail_sync_state.last_uid`` is also the ingestion cursor, so the uid
        # sequence lives under a separate key instead of stealing the cursor.
        key = f"__uid__:{folder}"
        with self._uid_lock:
            state = self._accounts.get_sync_state(self.account_id, key)
            uid = max(state.last_uid if state else 0, current_uid) + 1
            self._accounts.set_sync_state(
                SyncStateRecord(
                    account_id=self.account_id,
                    folder=key,
                    uidvalidity=state.uidvalidity if state else 1,
                    last_uid=uid,
                    updated_at=self._clock.now(),
                )
            )
            return uid

    def deliver(
        self,
        raw: bytes,
        *,
        folder: str = "INBOX",
        received_at: datetime | None = None,
    ) -> MessageRef:
        """Store an inbound message and wake the watcher of the account."""
        self.ensure_folder(folder)
        parser = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
        message_id = parser.get("Message-ID")
        from_pairs = getaddresses([str(parser.get("From", ""))])
        to = [addr for _name, addr in getaddresses([str(parser.get("To", ""))]) if addr]
        sender = from_pairs[0][1] if from_pairs else ""
        now = received_at or self._clock.now()
        digest = self._raw_store.put(raw)
        uid = self._allocate_uid(folder)
        self._messages.add(
            MessageRecord(
                id=str(uuid.uuid4()),
                account_id=self.account_id,
                folder=folder,
                uid=uid,
                direction="in",
                message_id_header=str(message_id).strip() if message_id else None,
                from_addr=sender,
                to=to,
                subject=str(parser.get("Subject", "")),
                date=now,
                received_at=now,
                raw_sha256=digest,
                size=len(raw),
                status="received",
            )
        )
        notify_simulator(self.account_id)
        return MessageRef(account_id=self.account_id, folder=folder, uidvalidity=1, uid=uid)

    # -------------------------------------------------------------- port API
    def connect(self) -> None:
        self._connected = True
        self._last_ok = self._clock.now()

    def close(self) -> None:
        self._connected = False

    def capabilities(self) -> MailboxCapabilities:
        return MailboxCapabilities(idle=True, move=True, uidplus=True)

    def ensure_folder(self, name: str) -> None:
        state = self._accounts.get_sync_state(self.account_id, name)
        if state is None:
            self._accounts.set_sync_state(
                SyncStateRecord(
                    account_id=self.account_id,
                    folder=name,
                    uidvalidity=1,
                    last_uid=0,
                    updated_at=self._clock.now(),
                )
            )
        sequence = self._accounts.get_sync_state(self.account_id, f"__uid__:{name}")
        if sequence is None:
            existing = self._messages.list_folder(self.account_id, name, since_uid=0, limit=10_000)
            self._accounts.set_sync_state(
                SyncStateRecord(
                    account_id=self.account_id,
                    folder=f"__uid__:{name}",
                    uidvalidity=1,
                    last_uid=max((item.uid for item in existing), default=0),
                    updated_at=self._clock.now(),
                )
            )

    def fetch_new(
        self,
        folder: str = "INBOX",
        *,
        since_uid: int | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[RawMessage]:
        simulator_event(self.account_id).clear()
        records = self._messages.list_folder(
            self.account_id, folder, since_uid=since_uid, since=since, limit=limit
        )
        result: list[RawMessage] = []
        for record in records:
            try:
                raw = self._raw_store.get(record.raw_sha256)
            except FileNotFoundError:
                self._last_error = f"raw message {record.raw_sha256[:12]} is missing"
                continue
            result.append(
                RawMessage(
                    ref=MessageRef(
                        account_id=self.account_id,
                        folder=folder,
                        uidvalidity=1,
                        uid=record.uid,
                    ),
                    raw=raw,
                    flags=frozenset(record.flags),
                    internal_date=record.received_at,
                    size=record.size or len(raw),
                )
            )
        return result

    def mark(
        self,
        ref: MessageRef,
        *,
        seen: bool | None = None,
        flagged: bool | None = None,
        answered: bool | None = None,
    ) -> None:
        record = self._messages.by_uid(self.account_id, ref.uid, folder=ref.folder)
        if record is None:
            return
        flags = set(record.flags)
        for flag, value in (
            ("\\Seen", seen),
            ("\\Flagged", flagged),
            ("\\Answered", answered),
        ):
            if value is True:
                flags.add(flag)
            elif value is False:
                flags.discard(flag)
        self._messages.set_flags(record.id, sorted(flags))

    def move(self, ref: MessageRef, dest_folder: str) -> MessageRef:
        record = self._messages.by_uid(self.account_id, ref.uid, folder=ref.folder)
        if record is None:
            # The pipeline may have relocated the same row already (send_auto
            # and the terminals own the business copy), so there is nothing to do.
            return MessageRef(
                account_id=self.account_id,
                folder=dest_folder,
                uidvalidity=1,
                uid=ref.uid,
            )
        if record.folder == dest_folder:
            return MessageRef(
                account_id=self.account_id,
                folder=dest_folder,
                uidvalidity=1,
                uid=record.uid,
            )
        uid = self._allocate_uid(dest_folder, current_uid=record.uid)
        self._messages.set_location(record.id, folder=dest_folder, uid=uid)
        return MessageRef(account_id=self.account_id, folder=dest_folder, uidvalidity=1, uid=uid)

    def watch(self, folder: str = "INBOX", *, timeout_s: float) -> Literal["new_mail", "timeout"]:
        del folder
        event = simulator_event(self.account_id)
        if event.wait(timeout=max(0.0, timeout_s)):
            event.clear()
            return "new_mail"
        return "timeout"

    def status(self) -> MailboxStatus:
        return MailboxStatus(
            account_id=self.account_id,
            connected=self._connected,
            mode="simulator",
            last_ok_at=self._last_ok,
            last_error=self._last_error,
        )
