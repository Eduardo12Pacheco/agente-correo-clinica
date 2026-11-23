"""Stateful fake ``IMAPClient`` for the adapter unit tests (D39)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from imapclient.exceptions import IMAPClientAbortError, LoginError

from clinic_email_agent.domain.clock import CLINIC_TZ


@dataclass
class FakeMessage:
    raw: bytes
    flags: set[str] = field(default_factory=set)
    internal_date: datetime = field(
        default_factory=lambda: datetime(2026, 12, 1, 9, 0, tzinfo=CLINIC_TZ)
    )


class FakeIMAPClient:
    """Subset of the imapclient API used by ``ImapMailbox``."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs
        self.folders: dict[str, dict[int, FakeMessage]] = {
            "INBOX": {},
            "Procesados": {},
            "Cuarentena": {},
        }
        self.capabilities = {"IDLE", "MOVE", "UIDPLUS"}
        self.selected = "INBOX"
        self.logged_in: tuple[str, str] | None = None
        self.oauth: tuple[str, str] | None = None
        self.started_tls = False
        self.logged_out = False
        self.copied: list[tuple[list[int], str]] = []
        self.moved: list[tuple[list[int], str]] = []
        self.expunged: list[list[int]] = []
        self.idle_calls = 0
        self.idle_responses: list[Any] = []
        self.idle_raises: Exception | None = None
        self.fetch_calls: list[tuple[list[int], tuple[str, ...]]] = []
        self.uidvalidity = 1
        self.search_criteria: list[Any] = []

    # ------------------------------------------------------------- connection
    def login(self, username: str, password: str) -> None:
        if password == "wrong":
            raise LoginError("authentication failed for secret-canary-password")
        self.logged_in = (username, password)

    def oauth2_login(self, user: str, access_token: str, mech: str = "XOAUTH2") -> None:
        del mech
        self.oauth = (user, access_token)

    def starttls(self, ssl_context: Any = None) -> None:
        self.started_tls = ssl_context is not None

    def logout(self) -> None:
        self.logged_out = True

    def has_capability(self, capability: str) -> bool:
        return capability in self.capabilities

    # ---------------------------------------------------------------- folders
    def folder_exists(self, name: str) -> bool:
        return name in self.folders

    def create_folder(self, name: str) -> None:
        self.folders.setdefault(name, {})

    def select_folder(self, name: str, readonly: bool = False) -> dict[bytes, Any]:
        del readonly
        self.selected = name
        self.folders.setdefault(name, {})
        return {b"UIDVALIDITY": self.uidvalidity, b"EXISTS": len(self.folders[name])}

    def search(self, criteria: Any, charset: str | None = None) -> list[int]:
        del charset
        self.search_criteria.append(criteria)
        messages = self.folders[self.selected]
        if criteria == ["ALL"]:
            return sorted(messages)
        if isinstance(criteria, list) and criteria and criteria[0] == "UID":
            expression = str(criteria[1])
            if expression.endswith(":*"):
                start = int(expression[:-2])
                return sorted(uid for uid in messages if uid >= start)
        return sorted(messages)

    def fetch(self, messages: list[int], data: list[str]) -> dict[int, dict[bytes, Any]]:
        self.fetch_calls.append((messages, tuple(data)))
        result: dict[int, dict[bytes, Any]] = {}
        for uid in messages:
            message = self.folders[self.selected].get(uid)
            if message is None:
                continue
            entry: dict[bytes, Any] = {
                b"RFC822.SIZE": len(message.raw),
                b"FLAGS": tuple(flag.encode() for flag in message.flags),
                b"INTERNALDATE": message.internal_date,
            }
            if any(item.startswith("BODY") for item in data):
                entry[b"BODY[]"] = message.raw
            result[uid] = entry
        return result

    def add_flags(self, messages: list[int], flags: list[str]) -> None:
        for uid in messages:
            self.folders[self.selected][uid].flags.update(flags)

    def remove_flags(self, messages: list[int], flags: list[str]) -> None:
        for uid in messages:
            self.folders[self.selected][uid].flags.difference_update(flags)

    def move(self, messages: list[int], folder: str) -> dict[bytes, Any]:
        self.moved.append((list(messages), folder))
        self._relocate(messages, folder)
        return {b"COPYUID": b"1 1:1 7"}

    def copy(self, messages: list[int], folder: str) -> dict[bytes, Any]:
        self.copied.append((list(messages), folder))
        destination = self.folders.setdefault(folder, {})
        for uid in messages:
            destination[max(destination, default=0) + 1] = self.folders[self.selected][uid]
        return {b"COPYUID": b"1 1:1 9"}

    def uid_expunge(self, messages: list[int]) -> None:
        self.expunged.append(list(messages))
        for uid in messages:
            self.folders[self.selected].pop(uid, None)

    def expunge(self, messages: list[int] | None = None) -> None:
        self.expunged.append(list(messages or []))
        doomed = [
            uid
            for uid, message in self.folders[self.selected].items()
            if "\\Deleted" in message.flags
        ]
        for uid in doomed:
            self.folders[self.selected].pop(uid, None)

    def _relocate(self, messages: list[int], folder: str) -> None:
        source = self.folders[self.selected]
        destination = self.folders.setdefault(folder, {})
        for uid in messages:
            message = source.pop(uid)
            destination[max(destination, default=0) + 1] = message

    # ------------------------------------------------------------------- IDLE
    def idle(self) -> None:
        self.idle_calls += 1

    def idle_check(self, timeout: float | None = None) -> list[Any]:
        del timeout
        if self.idle_raises is not None:
            error = self.idle_raises
            self.idle_raises = None
            raise error
        return self.idle_responses

    def idle_done(self) -> None:
        return None

    # ---------------------------------------------------------------- helpers
    def add_message(self, raw: bytes, *, uid: int | None = None) -> int:
        target = uid if uid is not None else max(self.folders[self.selected], default=0) + 1
        self.folders[self.selected][target] = FakeMessage(raw)
        return target


class AbortingFakeClient(FakeIMAPClient):
    """Client whose IDLE aborts every time, used for the reconnect test."""

    def idle_check(self, timeout: float | None = None) -> list[Any]:
        del timeout
        raise IMAPClientAbortError("connection aborted")
