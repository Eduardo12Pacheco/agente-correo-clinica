"""In-memory mailbox and sender used by the contract suite and tests (S1).

The class is deliberately small: it implements exactly the behaviour the
contract suite requires, so a passing contract run proves the ports are usable
without any external service.
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, field
from datetime import datetime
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
from clinic_email_agent.domain.clock import CLINIC_TZ, Clock


@dataclass
class _Entry:
    uid: int
    raw: bytes
    flags: set[str] = field(default_factory=set)
    internal_date: datetime = field(default_factory=lambda: datetime.now(tz=CLINIC_TZ))


class InMemoryMailbox:
    """``MailboxPort`` backed by dictionaries (no persistence)."""

    def __init__(self, *, account_id: str = "memory", clock: Clock | None = None) -> None:
        self.account_id = account_id
        self._clock = clock
        self._folders: dict[str, list[_Entry]] = {"INBOX": []}
        self._uidvalidity = 1
        self._next_uid: dict[str, int] = {"INBOX": 1}
        self._event = threading.Event()
        self._lock = threading.RLock()
        self._connected = False
        self._last_ok: datetime | None = None
        self._last_error: str | None = None

    # ----------------------------------------------------------------- helpers
    def deliver(
        self,
        raw: bytes,
        *,
        folder: str = "INBOX",
        internal_date: datetime | None = None,
    ) -> MessageRef:
        """Append ``raw`` to a folder as a new message and wake watchers."""
        with self._lock:
            self.ensure_folder(folder)
            uid = self._next_uid[folder]
            self._next_uid[folder] = uid + 1
            now = internal_date or (
                self._clock.now() if self._clock else datetime.now(tz=CLINIC_TZ)
            )
            self._folders[folder].append(_Entry(uid=uid, raw=raw, internal_date=now))
            self._event.set()
            return MessageRef(
                account_id=self.account_id, folder=folder, uidvalidity=self._uidvalidity, uid=uid
            )

    def _find(self, ref: MessageRef) -> _Entry:
        for entry in self._folders.get(ref.folder, []):
            if entry.uid == ref.uid:
                return entry
        raise KeyError(f"{ref.folder}/{ref.uid}")

    # -------------------------------------------------------------- port API
    def connect(self) -> None:
        self._connected = True
        self._last_ok = self._clock.now() if self._clock else None

    def close(self) -> None:
        self._connected = False

    def capabilities(self) -> MailboxCapabilities:
        return MailboxCapabilities(idle=True, move=True, uidplus=True)

    def ensure_folder(self, name: str) -> None:
        with self._lock:
            self._folders.setdefault(name, [])
            self._next_uid.setdefault(name, 1)

    def fetch_new(
        self,
        folder: str = "INBOX",
        *,
        since_uid: int | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[RawMessage]:
        self.ensure_folder(folder)
        threshold = since_uid or 0
        with self._lock:
            self._event.clear()
            entries = [
                entry
                for entry in self._folders[folder]
                if entry.uid > threshold and (since is None or entry.internal_date >= since)
            ][:limit]
            return [
                RawMessage(
                    ref=MessageRef(
                        account_id=self.account_id,
                        folder=folder,
                        uidvalidity=self._uidvalidity,
                        uid=entry.uid,
                    ),
                    raw=entry.raw,
                    flags=frozenset(entry.flags),
                    internal_date=entry.internal_date,
                    size=len(entry.raw),
                )
                for entry in entries
            ]

    def mark(
        self,
        ref: MessageRef,
        *,
        seen: bool | None = None,
        flagged: bool | None = None,
        answered: bool | None = None,
    ) -> None:
        with self._lock:
            entry = self._find(ref)
            for flag, value in (
                ("\\Seen", seen),
                ("\\Flagged", flagged),
                ("\\Answered", answered),
            ):
                if value is True:
                    entry.flags.add(flag)
                elif value is False:
                    entry.flags.discard(flag)

    def move(self, ref: MessageRef, dest_folder: str) -> MessageRef:
        with self._lock:
            self.ensure_folder(dest_folder)
            entry = self._find(ref)
            self._folders[ref.folder].remove(entry)
            uid = self._next_uid[dest_folder]
            self._next_uid[dest_folder] = uid + 1
            entry.uid = uid
            self._folders[dest_folder].append(entry)
            return MessageRef(
                account_id=self.account_id,
                folder=dest_folder,
                uidvalidity=self._uidvalidity,
                uid=uid,
            )

    def watch(self, folder: str = "INBOX", *, timeout_s: float) -> Literal["new_mail", "timeout"]:
        del folder
        signalled = self._event.wait(timeout=max(0.0, timeout_s))
        if not signalled:
            return "timeout"
        self._event.clear()
        return "new_mail"

    def status(self) -> MailboxStatus:
        return MailboxStatus(
            account_id=self.account_id,
            connected=self._connected,
            mode="memory",
            last_ok_at=self._last_ok,
            last_error=self._last_error,
        )


class InMemorySender:
    """``SenderPort`` that renders RFC 5322 bytes and keeps them in memory."""

    def __init__(self, *, clock: Clock | None = None) -> None:
        self._clock = clock
        self.sent: list[tuple[OutgoingMessage, bytes, str]] = []

    def send(self, message: OutgoingMessage) -> SendReceipt:
        now = self._clock.now() if self._clock else datetime.now(tz=CLINIC_TZ)
        raw, message_id = build_rfc5322(message, now=now)
        digest = hashlib.sha256(raw).hexdigest()
        self.sent.append((message, raw, message_id))
        return SendReceipt(message_id=message_id, sent_at=now, raw_sha256=digest)

    def health(self) -> SenderHealth:
        return SenderHealth(ok=True, detail="in-memory", provider="memory")


__all__ = ["InMemoryMailbox", "InMemorySender"]
