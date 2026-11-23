"""GreenMail compose helper shared by docker and contract tests (S3, D41)."""

from __future__ import annotations

import shutil
import smtplib
import ssl
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import httpx

from clinic_email_agent.adapters.mail.imap import ImapMailbox
from clinic_email_agent.adapters.mail.smtp import SmtpSender
from clinic_email_agent.domain.clock import Clock
from tests.contract.conftest import MailContract

ROOT = Path(__file__).resolve().parents[2]
PROJECT = "agente-correo-clinica"
COMPOSE = ROOT / "compose.dev.yml"
READY_URL = "http://127.0.0.1:23080/api/service/readiness"
CLINIC_ADDRESS = "citas@ceibo-dental.example"
CLINIC_USER = "citas"
CLINIC_PASSWORD = "citas-secret"


def compose_up() -> None:
    subprocess.run(  # noqa: S603 - argv is fixed; docker is resolved with shutil.which
        [
            shutil.which("docker") or "docker",
            "compose",
            "-p",
            PROJECT,
            "-f",
            str(COMPOSE),
            "up",
            "-d",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def compose_down() -> None:
    subprocess.run(  # noqa: S603 - argv is fixed; docker is resolved with shutil.which
        [
            shutil.which("docker") or "docker",
            "compose",
            "-p",
            PROJECT,
            "-f",
            str(COMPOSE),
            "down",
            "-v",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


def wait_ready(timeout_s: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            if httpx.get(READY_URL, timeout=2.0).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("GreenMail did not become ready")


def reset() -> None:
    httpx.post("http://127.0.0.1:23080/api/service/reset", timeout=10.0)


def ensure_running() -> None:
    compose_up()
    wait_ready()


def raw_delivery(
    raw: bytes,
    *,
    sender: str = CLINIC_ADDRESS,
    login: str = CLINIC_USER,
    password: str = CLINIC_PASSWORD,
) -> None:
    """Deliver raw RFC 5322 bytes through the GreenMail SMTPS port."""
    context = ssl._create_unverified_context()  # noqa: S323 - local self-signed cert
    with smtplib.SMTP_SSL("127.0.0.1", 23465, context=context, timeout=30) as client:
        client.login(login, password)
        client.sendmail(sender, [CLINIC_ADDRESS], raw)


def clinic_sender(clock: Clock) -> SmtpSender:
    return SmtpSender(
        account_id="imap-local",
        host="127.0.0.1",
        port=23465,
        security="ssl",
        username=CLINIC_USER,
        password=CLINIC_PASSWORD,
        verify_certs=False,
        clock=clock,
    )


def clinic_mailbox(clock: Clock, *, account_id: str = "imap-local") -> ImapMailbox:
    return ImapMailbox(
        account_id=account_id,
        host="127.0.0.1",
        port=23993,
        security="ssl",
        username=CLINIC_USER,
        password=CLINIC_PASSWORD,
        verify_certs=False,
        clock=clock,
        idle_reissue_s=1,
        poll_interval_s=1,
    )


def greenmail_contract(tmp_path: Path, clock: Clock) -> Iterator[MailContract]:
    del tmp_path
    ensure_running()
    reset()
    mailbox = clinic_mailbox(clock)
    sender = clinic_sender(clock)
    mailbox.connect()

    def deliver(raw: bytes) -> None:
        raw_delivery(raw)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if mailbox.fetch_new("INBOX", limit=10):
                return
            time.sleep(0.05)
        raise RuntimeError("delivered message did not appear in INBOX")

    try:
        yield MailContract(
            mailbox=mailbox,
            sender=sender,
            deliver=deliver,
            account_id="imap-local",
        )
    finally:
        mailbox.close()


__all__ = [
    "compose_down",
    "compose_up",
    "ensure_running",
    "greenmail_contract",
    "raw_delivery",
    "reset",
    "wait_ready",
]
