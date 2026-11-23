"""Mailbox and sender ports plus their wire models (S1, S8).

The application layer only knows these Protocols. The in-memory, simulator,
IMAP and SMTP adapters implement them; the contract-test suite exercises the
same behaviour for every implementation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

OutgoingKind = Literal["reply", "ack", "auto", "emergency_ack"]
MailboxMode = Literal["idle", "polling", "simulator", "memory"]


class _MailModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MessageRef(_MailModel):
    """Stable address of one message inside one mailbox."""

    account_id: str
    folder: str
    uidvalidity: int
    uid: int


class RawMessage(_MailModel):
    """Raw RFC 5322 bytes plus the envelope metadata of one message."""

    ref: MessageRef
    raw: bytes
    flags: frozenset[str] = frozenset()
    internal_date: datetime
    size: int = Field(ge=0)


class MailboxCapabilities(_MailModel):
    """Optional IMAP capabilities the watcher may use."""

    idle: bool = False
    move: bool = False
    uidplus: bool = False


class MailboxStatus(_MailModel):
    """Connection status shown in Ajustes and ``mail accounts list``."""

    account_id: str
    connected: bool = False
    mode: MailboxMode = "simulator"
    last_ok_at: datetime | None = None
    last_error: str | None = None
    backoff_s: int = 0


class OutgoingMessage(_MailModel):
    """One message the clinic sends (reply, acknowledgement or auto-reply)."""

    from_addr: str
    from_name: str | None = None
    to: list[str] = Field(min_length=1)
    cc: list[str] = Field(default_factory=list)
    subject: str = ""
    body_text: str
    in_reply_to: str | None = None
    references: list[str] = Field(default_factory=list)
    headers: dict[str, str] = Field(default_factory=dict)
    kind: OutgoingKind = "reply"
    ticket: str | None = None


class SendReceipt(_MailModel):
    """Receipt returned by every sender after a successful send."""

    message_id: str
    sent_at: datetime
    raw_sha256: str = ""


class SenderHealth(_MailModel):
    """Health of the configured sender (never contains credentials)."""

    ok: bool
    detail: str = ""
    provider: str = ""


@runtime_checkable
class MailboxPort(Protocol):
    """Read side of a mail channel."""

    account_id: str

    def connect(self) -> None: ...

    def close(self) -> None: ...

    def capabilities(self) -> MailboxCapabilities: ...

    def ensure_folder(self, name: str) -> None: ...

    def fetch_new(
        self,
        folder: str = "INBOX",
        *,
        since_uid: int | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[RawMessage]: ...

    def mark(
        self,
        ref: MessageRef,
        *,
        seen: bool | None = None,
        flagged: bool | None = None,
        answered: bool | None = None,
    ) -> None: ...

    def move(self, ref: MessageRef, dest_folder: str) -> MessageRef: ...

    def watch(
        self, folder: str = "INBOX", *, timeout_s: float
    ) -> Literal["new_mail", "timeout"]: ...

    def status(self) -> MailboxStatus: ...


@runtime_checkable
class SenderPort(Protocol):
    """Write side of a mail channel; ``GuardedSender`` wraps every instance."""

    def send(self, message: OutgoingMessage) -> SendReceipt: ...

    def health(self) -> SenderHealth: ...


__all__ = [
    "MailboxCapabilities",
    "MailboxMode",
    "MailboxPort",
    "MailboxStatus",
    "MessageRef",
    "OutgoingKind",
    "OutgoingMessage",
    "RawMessage",
    "SendReceipt",
    "SenderHealth",
    "SenderPort",
]
