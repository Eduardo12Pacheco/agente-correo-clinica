"""Watcher loop, exponential backoff and graceful shutdown (S7, D39)."""

from __future__ import annotations

import random
import threading
import time
from collections.abc import Callable
from typing import Literal

from clinic_email_agent.application.ports.mail import MailboxPort
from clinic_email_agent.application.services.ingestion import (
    IngestionService,
    IngestionSettings,
    PipelineRunPort,
    PollReport,
)
from clinic_email_agent.domain.errors import AuthFailed

_MAX_AUTH_FAILURES = 3


def backoff_delay(
    attempt: int,
    *,
    max_s: int = 900,
    rng: random.Random | None = None,
) -> float:
    """Return ``min(max_s, 2**attempt)`` plus jitter in ``[0, 1)`` (D39)."""
    generator = rng or random.Random(0)  # noqa: S311 - jitter is not security-sensitive
    base = min(max_s, 2 ** max(0, attempt))
    return float(base) + generator.random()


class Watcher:
    """Continuously watch a mailbox and ingest new messages until stopped."""

    def __init__(  # noqa: PLR0913 - explicit injection points for deterministic tests
        self,
        *,
        mailbox: MailboxPort,
        ingestion: IngestionService,
        account_id: str,
        runner: PipelineRunPort,
        settings: IngestionSettings | None = None,
        poll_interval_s: int = 60,
        idle_reissue_s: int = 540,
        backoff_max_s: int = 900,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self._mailbox = mailbox
        self._ingestion = ingestion
        self._account_id = account_id
        self._runner = runner
        self._settings = settings or IngestionSettings()
        self._poll_interval_s = poll_interval_s
        self._idle_reissue_s = idle_reissue_s
        self._backoff_max_s = backoff_max_s
        self._sleep = sleep
        self._rng = rng or random.Random(0)  # noqa: S311 - jitter is not security-sensitive
        self._auth_failures = 0
        self._last_report = PollReport()
        self.status: Literal["running", "stopped", "auth_failed"] = "stopped"

    @property
    def auth_failures(self) -> int:
        return self._auth_failures

    @property
    def last_report(self) -> PollReport:
        return self._last_report

    def run(self, stop: threading.Event) -> None:
        """Poll until ``stop`` is set; reconnects with exponential backoff."""
        self.status = "running"
        attempt = 0
        while not stop.is_set():
            try:
                delivered = self._mailbox.watch("INBOX", timeout_s=self._watch_timeout())
                if delivered == "new_mail" or not self._mailbox.capabilities().idle:
                    self._last_report = self._ingestion.poll_once(
                        self._mailbox,
                        self._account_id,
                        self._runner,
                        self._settings,
                    )
                attempt = 0
            except AuthFailed:
                self._auth_failures += 1
                if self._auth_failures >= _MAX_AUTH_FAILURES:
                    self.status = "auth_failed"
                    return
                self._sleep(
                    backoff_delay(self._auth_failures - 1, max_s=self._backoff_max_s, rng=self._rng)
                )
            except Exception:
                attempt += 1
                self._sleep(backoff_delay(attempt - 1, max_s=self._backoff_max_s, rng=self._rng))
        self.status = "stopped"

    def run_once(self) -> PollReport:
        """Poll exactly once (used by ``process --since`` and tests)."""
        self._last_report = self._ingestion.poll_once(
            self._mailbox, self._account_id, self._runner, self._settings
        )
        return self._last_report

    def _watch_timeout(self) -> float:
        capabilities = self._mailbox.capabilities()
        if capabilities.idle:
            return float(min(self._idle_reissue_s, max(1, self._poll_interval_s)))
        return float(max(1, self._poll_interval_s))


__all__ = ["Watcher", "backoff_delay"]
