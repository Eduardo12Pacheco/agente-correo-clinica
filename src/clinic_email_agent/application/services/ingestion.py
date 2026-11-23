"""Polling ingestion: mailbox -> pipeline -> folders (S6, S7, D39)."""

from __future__ import annotations

import contextlib
import hashlib
from dataclasses import dataclass
from datetime import datetime
from email import policy
from email.parser import BytesParser
from typing import Any, Protocol

from clinic_email_agent.application.graph.runner import RunResult
from clinic_email_agent.application.ports.mail import MailboxPort, RawMessage
from clinic_email_agent.application.ports.rawstore import RawStorePort
from clinic_email_agent.application.ports.repositories import (
    AccountRepo,
    MessageRecord,
    MessageRepo,
    SyncStateRecord,
)
from clinic_email_agent.domain.clock import Clock, ensure_aware
from clinic_email_agent.domain.errors import AlreadyProcessed

_MAX_FAILED_ATTEMPTS = 3


class PipelineRunPort(Protocol):
    """The subset of ``PipelineRunner`` ingestion needs."""

    def run(
        self,
        raw: bytes,
        *,
        account_id: str,
        received_at: datetime,
        settings_override: dict[str, Any] | None = None,
    ) -> RunResult: ...


@dataclass(frozen=True)
class IngestionSettings:
    """Effective ingestion limits; built from ``AgentSettings`` by the caller."""

    max_message_bytes: int = 26_214_400
    limit: int = 100
    processed_folder: str = "Procesados"
    quarantine_folder: str = "Cuarentena"
    automatic_folder: str = "Automaticos"


@dataclass(frozen=True)
class PollReport:
    """Counters of one ``poll_once`` call."""

    fetched: int = 0
    processed: int = 0
    skipped: int = 0
    failed: int = 0


@dataclass(frozen=True)
class _Outcome:
    destination: str
    answered: bool


class IngestionService:
    """Fetch new mail, run the pipeline once per message and file the result."""

    def __init__(
        self,
        *,
        messages: MessageRepo,
        accounts: AccountRepo,
        raw_store: RawStorePort,
        clock: Clock,
    ) -> None:
        self._messages = messages
        self._accounts = accounts
        self._raw_store = raw_store
        self._clock = clock

    # ------------------------------------------------------------------- API
    def poll_once(  # noqa: PLR0913 - the plan fixes this ingestion signature
        self,
        mailbox: MailboxPort,
        account_id: str,
        runner: PipelineRunPort,
        settings: IngestionSettings | None = None,
        *,
        folder: str = "INBOX",
        since: datetime | None = None,
    ) -> PollReport:
        """Fetch and process every new message, returning deterministic counters."""
        limits = settings or IngestionSettings()
        state = self._accounts.get_sync_state(account_id, folder)
        since_uid = None if since is not None else (state.last_uid if state else None)
        items = mailbox.fetch_new(folder, since_uid=since_uid, since=since, limit=limits.limit)
        uidvalidity = items[0].ref.uidvalidity if items else (state.uidvalidity if state else 1)
        if state is not None and items and uidvalidity != state.uidvalidity:
            # UIDVALIDITY changed: restart from zero and rely on the Message-ID
            # dedupe rather than trusting the old uid counter (D39).
            items = mailbox.fetch_new(folder, since_uid=0, since=since, limit=limits.limit)
            uidvalidity = items[0].ref.uidvalidity if items else state.uidvalidity
            since_uid = None

        high_water = state.last_uid if state is not None and since_uid is not None else 0
        processed = skipped = failed = 0
        for item in items:
            key = f"ref:{item.ref.uidvalidity}:{item.ref.uid}"
            if self._messages.is_processed(account_id, key):
                skipped += 1
                high_water = max(high_water, item.ref.uid)
                continue
            if item.size > limits.max_message_bytes or not item.raw:
                self._skip(mailbox, item, account_id, limits)
                self._mark_ref(account_id, key)
                skipped += 1
                high_water = max(high_water, item.ref.uid)
                continue
            existing = self._existing(item)
            if existing is not None and existing.status not in {"received", "failed"}:
                destination = (
                    limits.processed_folder if existing.folder == "INBOX" else existing.folder
                )
                self._file(mailbox, item, existing.id, destination)
                self._mark_ref(account_id, key)
                skipped += 1
                high_water = max(high_water, item.ref.uid)
                continue
            succeeded = self._process(mailbox, account_id, runner, item, limits)
            if succeeded:
                processed += 1
                high_water = max(high_water, item.ref.uid)
            else:
                failed += 1
                parked = self._park_if_exhausted(mailbox, item, account_id, limits)
                if parked:
                    high_water = max(high_water, item.ref.uid)
                    continue
                # Retry this message on the next poll before moving forward.
                break
        self._accounts.set_sync_state(
            SyncStateRecord(
                account_id=account_id,
                folder=folder,
                uidvalidity=uidvalidity,
                last_uid=high_water,
                updated_at=self._clock.now(),
            )
        )
        return PollReport(fetched=len(items), processed=processed, skipped=skipped, failed=failed)

    def since_limit(self, settings: IngestionSettings | None = None) -> int:
        """Return the fetch limit resolved from settings (small helper for callers)."""
        return (settings or IngestionSettings()).limit

    # -------------------------------------------------------------- internals
    def _process(
        self,
        mailbox: MailboxPort,
        account_id: str,
        runner: PipelineRunPort,
        item: RawMessage,
        limits: IngestionSettings,
    ) -> bool:
        try:
            result = runner.run(
                item.raw, account_id=account_id, received_at=ensure_aware(item.internal_date)
            )
        except Exception:
            return False
        if result.outcome == "failed":
            return False
        record = self._existing(item)
        outcome = self._classify(result)
        destination = outcome.destination
        if record is not None and record.folder != "INBOX":
            destination = record.folder
        self._file(
            mailbox,
            item,
            record.id if record is not None else result.message_id,
            destination,
            answered=outcome.answered,
        )
        self._mark_ref(account_id, f"ref:{item.ref.uidvalidity}:{item.ref.uid}")
        return True

    def _classify(self, result: RunResult) -> _Outcome:
        if result.outcome == "suppress":
            return _Outcome(destination="Automaticos", answered=False)
        if result.outcome == "quarantine":
            return _Outcome(destination="Cuarentena", answered=False)
        answered = any(name in {"mail.auto_sent", "mail.sent"} for name, _payload in result.events)
        return _Outcome(destination="Procesados", answered=answered)

    def _park_if_exhausted(
        self,
        mailbox: MailboxPort,
        item: RawMessage,
        account_id: str,
        limits: IngestionSettings,
    ) -> bool:
        record = self._existing(item)
        if record is None or record.attempts < _MAX_FAILED_ATTEMPTS:
            return False
        self._file(mailbox, item, record.id, limits.processed_folder)
        self._mark_ref(account_id, f"ref:{item.ref.uidvalidity}:{item.ref.uid}")
        return True

    def _skip(
        self,
        mailbox: MailboxPort,
        item: RawMessage,
        account_id: str,
        limits: IngestionSettings,
    ) -> None:
        record = self._existing(item)
        self._file(
            mailbox,
            item,
            record.id if record is not None else "",
            limits.processed_folder,
        )

    def _file(
        self,
        mailbox: MailboxPort,
        item: RawMessage,
        message_id: str,
        destination: str,
        *,
        answered: bool = False,
    ) -> None:
        record = self._messages.by_id(message_id) if message_id else None
        with contextlib.suppress(KeyError, ValueError):
            mailbox.ensure_folder(destination)
        if record is not None:
            flags = set(record.flags)
            flags.add("\\Seen")
            if answered:
                flags.add("\\Answered")
            with contextlib.suppress(KeyError):
                self._messages.set_flags(record.id, sorted(flags))
        else:
            with contextlib.suppress(KeyError, ValueError):
                mailbox.mark(item.ref, seen=True, answered=answered)
        # The simulator may have relocated the row already (the pipeline owns
        # the business copy); its move is then a no-op. IMAP always needs the
        # server-side move even when the business row already changed folder.
        moved = item.ref
        with contextlib.suppress(KeyError, ValueError):
            moved = mailbox.move(item.ref, destination)
        if message_id:
            with contextlib.suppress(KeyError):
                self._messages.set_location(message_id, folder=destination, uid=moved.uid)

    def _mark_ref(self, account_id: str, key: str) -> None:
        with contextlib.suppress(AlreadyProcessed):
            self._messages.mark_processed(account_id, key)

    def _existing(self, item: RawMessage) -> MessageRecord | None:
        digest = hashlib.sha256(item.raw).hexdigest()
        record = self._messages.by_raw_sha256(digest)
        if record is not None:
            return record
        message = BytesParser(policy=policy.default).parsebytes(item.raw, headersonly=True)
        header = message.get("Message-ID")
        if header:
            return self._messages.by_message_id_header(str(header))
        return None
