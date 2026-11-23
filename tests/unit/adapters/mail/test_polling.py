"""Watcher backoff, graceful stop and auth handling (S7, D39)."""

from __future__ import annotations

import threading
from random import Random

from clinic_email_agent.adapters.mail.polling import Watcher, backoff_delay
from clinic_email_agent.application.ports.mail import (
    MailboxCapabilities,
    MailboxStatus,
)
from clinic_email_agent.application.services.ingestion import IngestionSettings, PollReport
from clinic_email_agent.domain.errors import AuthFailed


class _Rng(Random):
    def random(self) -> float:
        return 0.0


class _Mailbox:
    account_id = "sim"

    def __init__(self, *, idle: bool = True) -> None:
        self.idle = idle

    def capabilities(self) -> MailboxCapabilities:
        return MailboxCapabilities(idle=self.idle, move=True, uidplus=True)

    def watch(self, folder: str = "INBOX", *, timeout_s: float) -> str:
        del folder, timeout_s
        return "new_mail"

    def status(self) -> MailboxStatus:
        return MailboxStatus(account_id="sim", connected=True, mode="simulator")


class _Ingestion:
    def __init__(self, stop: threading.Event | None = None) -> None:
        self.calls = 0
        self._stop = stop

    def poll_once(self, *args: object, **kwargs: object) -> PollReport:
        del args, kwargs
        self.calls += 1
        if self._stop is not None:
            self._stop.set()
        return PollReport(fetched=1, processed=1)


class _Runner:
    def run(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("never called by poll_once fakes")


def test_backoff_delay_is_exponential_with_jitter() -> None:
    rng = _Rng(0)
    assert [backoff_delay(attempt, rng=rng) for attempt in range(4)] == [1.0, 2.0, 4.0, 8.0]
    assert backoff_delay(10, max_s=60, rng=rng) == 60.0


def test_watcher_stops_gracefully_on_the_stop_event() -> None:
    stop = threading.Event()
    ingestion = _Ingestion(stop)

    def sleep(_seconds: float) -> None:
        stop.set()

    watcher = Watcher(
        mailbox=_Mailbox(),
        ingestion=ingestion,  # type: ignore[arg-type]
        account_id="sim",
        runner=_Runner(),
        settings=IngestionSettings(),
        sleep=sleep,
        poll_interval_s=1,
    )
    watcher.run(stop)
    assert watcher.status == "stopped"
    assert ingestion.calls == 1


def test_watcher_retries_with_backoff_after_a_connection_error() -> None:
    stop = threading.Event()
    delays: list[float] = []

    class FlakyMailbox(_Mailbox):
        def __init__(self) -> None:
            super().__init__()
            self.calls = 0

        def watch(self, folder: str = "INBOX", *, timeout_s: float) -> str:
            del folder, timeout_s
            self.calls += 1
            raise OSError("connection reset")

    def sleep(seconds: float) -> None:
        delays.append(seconds)
        if len(delays) >= 3:
            stop.set()

    watcher = Watcher(
        mailbox=FlakyMailbox(),
        ingestion=_Ingestion(),  # type: ignore[arg-type]
        account_id="sim",
        runner=_Runner(),
        sleep=sleep,
        rng=_Rng(0),
    )
    watcher.run(stop)
    assert delays == [1.0, 2.0, 4.0]
    assert watcher.status == "stopped"


def test_watcher_gives_up_after_three_auth_failures() -> None:
    stop = threading.Event()
    delays: list[float] = []

    class RejectingMailbox(_Mailbox):
        def watch(self, folder: str = "INBOX", *, timeout_s: float) -> str:
            del folder, timeout_s
            raise AuthFailed("bad credentials")

    def sleep(seconds: float) -> None:
        delays.append(seconds)

    watcher = Watcher(
        mailbox=RejectingMailbox(),
        ingestion=_Ingestion(),  # type: ignore[arg-type]
        account_id="sim",
        runner=_Runner(),
        sleep=sleep,
        rng=_Rng(0),
    )
    watcher.run(stop)
    assert watcher.status == "auth_failed"
    assert watcher.auth_failures == 3
    assert delays == [1.0, 2.0]


def test_polling_mode_still_polls_without_idle() -> None:
    stop = threading.Event()
    ingestion = _Ingestion(stop)

    def sleep(_seconds: float) -> None:
        stop.set()

    watcher = Watcher(
        mailbox=_Mailbox(idle=False),
        ingestion=ingestion,  # type: ignore[arg-type]
        account_id="sim",
        runner=_Runner(),
        sleep=sleep,
    )
    watcher.run(stop)
    assert ingestion.calls == 1
