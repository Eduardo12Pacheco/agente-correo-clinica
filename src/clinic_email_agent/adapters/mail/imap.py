"""IMAP mailbox adapter with TLS, IDLE, polling and reconnect (S4, D39)."""

from __future__ import annotations

import contextlib
import random
import ssl
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal, cast

from imapclient import IMAPClient
from imapclient.exceptions import IMAPClientAbortError, IMAPClientError, LoginError

from clinic_email_agent.adapters.mail.auth import (
    assert_secure_transport,
    make_tls_context,
)
from clinic_email_agent.adapters.mail.polling import backoff_delay
from clinic_email_agent.application.ports.mail import (
    MailboxCapabilities,
    MailboxStatus,
    MessageRef,
    RawMessage,
)
from clinic_email_agent.domain.clock import CLINIC_TZ, Clock, ensure_aware
from clinic_email_agent.domain.errors import AuthFailed, ChannelDisabled

_MAX_RECONNECT_ATTEMPTS = 4
_FLAG_SEEN = "\\Seen"
_FLAG_FLAGGED = "\\Flagged"
_FLAG_ANSWERED = "\\Answered"
_FLAG_OVERSIZED = "\\Oversized"


def _flag(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


def _body_key(entry: dict[Any, Any]) -> bytes | None:
    for key in (b"BODY[]", b"RFC822", b"BODY.PEEK[]"):
        if key in entry:
            return key
    return None


def _copyuid_uid(response: Any) -> int:
    """Extract the destination uid from a MOVE/COPYUID response when present."""
    if not isinstance(response, dict):
        return 0
    raw = response.get(b"COPYUID") or response.get("COPYUID")
    if not raw:
        return 0
    text = raw.decode() if isinstance(raw, bytes) else str(raw)
    try:
        return int(text.split()[-1].split(":")[-1])
    except (ValueError, IndexError):
        return 0


class ImapMailbox:
    """``MailboxPort`` over a real generic IMAP server."""

    def __init__(  # noqa: PLR0913 - explicit connection contract
        self,
        *,
        account_id: str,
        host: str,
        port: int,
        username: str,
        clock: Clock,
        security: str = "ssl",
        password: str | None = None,
        token_provider: Callable[[], str] | None = None,
        auth_mode: str = "password",
        verify_certs: bool = True,
        allow_insecure: bool = False,
        max_message_bytes: int = 26_214_400,
        idle_reissue_s: int = 540,
        poll_interval_s: int = 60,
        backoff_max_s: int = 900,
        timeout_s: float = 30.0,
        client_factory: Callable[..., IMAPClient] = IMAPClient,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self.account_id = account_id
        self._host = host
        self._port = port
        self._username = username
        self._security = security
        self._password = password
        self._token_provider = token_provider
        self._auth_mode = auth_mode
        self._verify_certs = verify_certs
        self._allow_insecure = allow_insecure
        self._max_message_bytes = max_message_bytes
        self._idle_reissue_s = idle_reissue_s
        self._poll_interval_s = poll_interval_s
        self._backoff_max_s = backoff_max_s
        self._timeout_s = timeout_s
        self._clock = clock
        self._client_factory = client_factory
        self._sleep = sleep
        self._rng = rng or random.Random(0)  # noqa: S311 - reconnect jitter, not crypto
        self._client: Any | None = None
        self._connected = False
        self._last_ok: datetime | None = None
        self._last_error: str | None = None

    # -------------------------------------------------------------- lifecycle
    def connect(self) -> None:
        assert_secure_transport(
            self._host, self._security, self._verify_certs, allow_insecure=self._allow_insecure
        )
        context = make_tls_context(verify_certs=self._verify_certs)
        try:
            client = self._open_client(context)
        except LoginError as error:
            self._last_error = "auth_failed"
            raise AuthFailed(f"IMAP authentication failed for {self._username}") from error
        except (IMAPClientError, OSError, ssl.SSLError) as error:
            self._last_error = type(error).__name__
            raise ChannelDisabled(
                f"cannot connect to IMAP server: {type(error).__name__}"
            ) from error
        self._client = client
        self._connected = True
        self._last_ok = self._clock.now()

    def _open_client(self, context: ssl.SSLContext) -> Any:
        if self._security == "ssl":
            client = self._client_factory(
                self._host,
                self._port,
                ssl=True,
                ssl_context=context,
                timeout=self._timeout_s,
            )
        elif self._security == "starttls":
            client = self._client_factory(
                self._host, self._port, ssl=False, timeout=self._timeout_s
            )
            client.starttls(ssl_context=context)
        else:
            client = self._client_factory(
                self._host, self._port, ssl=False, timeout=self._timeout_s
            )
        if self._auth_mode == "xoauth2":
            if self._token_provider is None:
                raise AuthFailed("xoauth2 auth requires an OAuth token provider")
            token = self._token_provider()
            client.oauth2_login(self._username, token)
        else:
            client.login(self._username, self._password or "")
        return client

    def close(self) -> None:
        if self._client is not None:
            with contextlib.suppress(Exception):
                self._client.logout()
        self._client = None
        self._connected = False

    def _ensure(self) -> Any:
        if self._client is None:
            self.connect()
        return self._client

    def _call(self, operation: Callable[[Any], Any]) -> Any:
        """Run an operation, reconnecting with backoff on transport failures."""
        for attempt in range(_MAX_RECONNECT_ATTEMPTS):
            try:
                return operation(self._ensure())
            except (IMAPClientAbortError, OSError, ssl.SSLError) as error:
                self._last_error = type(error).__name__
                self.close()
                if attempt == _MAX_RECONNECT_ATTEMPTS - 1:
                    raise
                self._sleep(backoff_delay(attempt, max_s=self._backoff_max_s, rng=self._rng))
        raise AssertionError("unreachable")  # pragma: no cover

    # ---------------------------------------------------------------- port API
    def capabilities(self) -> MailboxCapabilities:
        def probe(client: Any) -> MailboxCapabilities:
            return MailboxCapabilities(
                idle=bool(client.has_capability("IDLE")),
                move=bool(client.has_capability("MOVE")),
                uidplus=bool(client.has_capability("UIDPLUS")),
            )

        return cast(MailboxCapabilities, self._call(probe))

    def ensure_folder(self, name: str) -> None:
        def create(client: Any) -> None:
            if not client.folder_exists(name):
                client.create_folder(name)

        self._call(create)

    def fetch_new(
        self,
        folder: str = "INBOX",
        *,
        since_uid: int | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[RawMessage]:
        return cast(
            list[RawMessage],
            self._call(lambda client: self._fetch(client, folder, since_uid, since, limit)),
        )

    def _fetch(
        self,
        client: Any,
        folder: str,
        since_uid: int | None,
        since: datetime | None,
        limit: int,
    ) -> list[RawMessage]:
        selected = client.select_folder(folder)
        uidvalidity = int(selected.get(b"UIDVALIDITY", selected.get("UIDVALIDITY", 0)) or 1)
        if since_uid is not None:
            criteria: list[Any] = ["UID", f"{since_uid + 1}:*"]
        elif since is not None:
            local = ensure_aware(since).astimezone(CLINIC_TZ)
            criteria = ["SINCE", local.strftime("%d-%b-%Y")]
        else:
            criteria = ["ALL"]
        found = client.search(criteria)
        uids = sorted(
            int(uid) for uid in found if int(uid) > (since_uid if since_uid is not None else 0)
        )[:limit]
        messages: list[RawMessage] = []
        for uid in uids:
            meta = client.fetch([uid], ["RFC822.SIZE", "FLAGS", "INTERNALDATE"])
            entry = meta.get(uid, {}) if isinstance(meta, dict) else {}
            size = int(entry.get(b"RFC822.SIZE", 0) or 0)
            flags = {_flag(flag) for flag in entry.get(b"FLAGS", ())}
            internal = entry.get(b"INTERNALDATE") or self._clock.now()
            if size > self._max_message_bytes:
                raw = b""
                flags.add(_FLAG_OVERSIZED)
            else:
                body = client.fetch([uid], ["BODY.PEEK[]"])
                body_entry = body.get(uid, {}) if isinstance(body, dict) else {}
                key = _body_key(body_entry)
                raw = body_entry.get(key, b"") if key is not None else b""
                if isinstance(raw, str):
                    raw = raw.encode("utf-8", errors="replace")
            messages.append(
                RawMessage(
                    ref=MessageRef(
                        account_id=self.account_id,
                        folder=folder,
                        uidvalidity=uidvalidity,
                        uid=uid,
                    ),
                    raw=raw,
                    flags=frozenset(flags),
                    internal_date=(
                        internal
                        if internal.tzinfo is not None and internal.utcoffset() is not None
                        else internal.replace(tzinfo=CLINIC_TZ)
                    ),
                    size=size or len(raw),
                )
            )
        return messages

    def mark(
        self,
        ref: MessageRef,
        *,
        seen: bool | None = None,
        flagged: bool | None = None,
        answered: bool | None = None,
    ) -> None:
        def apply(client: Any) -> None:
            client.select_folder(ref.folder)
            for flag, value in (
                (_FLAG_SEEN, seen),
                (_FLAG_FLAGGED, flagged),
                (_FLAG_ANSWERED, answered),
            ):
                if value is True:
                    client.add_flags([ref.uid], [flag])
                elif value is False:
                    client.remove_flags([ref.uid], [flag])

        self._call(apply)

    def move(self, ref: MessageRef, dest_folder: str) -> MessageRef:
        def relocate(client: Any) -> MessageRef:
            client.select_folder(ref.folder)
            new_uid = 0
            if client.has_capability("MOVE"):
                new_uid = _copyuid_uid(client.move([ref.uid], dest_folder))
            else:
                new_uid = _copyuid_uid(client.copy([ref.uid], dest_folder))
                client.add_flags([ref.uid], ["\\Deleted"])
                if client.has_capability("UIDPLUS"):
                    client.uid_expunge([ref.uid])
                else:
                    client.expunge()
            selected = client.select_folder(dest_folder)
            uidvalidity = int(selected.get(b"UIDVALIDITY", selected.get("UIDVALIDITY", 0)) or 1)
            return MessageRef(
                account_id=self.account_id,
                folder=dest_folder,
                uidvalidity=uidvalidity,
                uid=new_uid or ref.uid,
            )

        return cast(MessageRef, self._call(relocate))

    def watch(self, folder: str = "INBOX", *, timeout_s: float) -> Literal["new_mail", "timeout"]:
        def wait(client: Any) -> Literal["new_mail", "timeout"]:
            if not client.has_capability("IDLE"):
                self._sleep(min(float(self._poll_interval_s), max(0.0, timeout_s)))
                return "timeout"
            client.select_folder(folder)
            client.idle()
            try:
                responses = client.idle_check(
                    timeout=min(float(self._idle_reissue_s), max(0.1, timeout_s))
                )
            finally:
                client.idle_done()
            if any(
                "EXISTS" in _flag(part)
                for item in responses
                for part in (item if isinstance(item, tuple) else (item,))
            ):
                return "new_mail"
            return "timeout"

        return cast(Literal["new_mail", "timeout"], self._call(wait))

    def status(self) -> MailboxStatus:
        mode: Literal["idle", "polling"] = "polling"
        if self._client is not None:
            with contextlib.suppress(Exception):
                mode = "idle" if self._client.has_capability("IDLE") else "polling"
        return MailboxStatus(
            account_id=self.account_id,
            connected=self._connected,
            mode=mode,
            last_ok_at=self._last_ok,
            last_error=self._last_error,
            backoff_s=0,
        )


__all__ = ["ImapMailbox"]
