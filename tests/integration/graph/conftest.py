"""Shared fixture for the LangGraph integration scenarios (T13)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime
from pathlib import Path

import pytest
from tests.support.fakes import FakeSender

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.container import Container, build_container
from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAppointmentRepo,
    SqlPatientRepo,
    SqlSeedStore,
)
from clinic_email_agent.application.services.seeding import seed
from clinic_email_agent.domain.clock import DEMO_NOW

CORPUS = Path("corpus") / "eml"


@dataclass
class Pipeline:
    container: Container
    sender: FakeSender

    def corpus(self, fixture: str) -> bytes:
        return (CORPUS / f"{fixture}.eml").read_bytes()

    def run(self, raw: bytes):
        return self.container.runner.run(
            raw, account_id="sim", received_at=self.container.clock.now()
        )

    def email(
        self,
        *,
        sender: str,
        subject: str,
        body: str,
        message_id: str,
        in_reply_to: str | None = None,
        references: list[str] | None = None,
    ) -> bytes:
        message = EmailMessage(policy=SMTP)
        message["From"] = sender
        message["To"] = "citas@ceibo-dental.example"
        message["Subject"] = subject
        message["Date"] = format_datetime(DEMO_NOW)
        message["Message-ID"] = message_id
        if in_reply_to:
            message["In-Reply-To"] = in_reply_to
        if references:
            message["References"] = " ".join(references)
        message.set_content(body)
        return message.as_bytes()


@pytest.fixture
def make_pipeline(tmp_path: Path) -> Callable[..., Pipeline]:
    created: list[Container] = []

    def factory(*, llm=None, parser=None, settings: AgentSettings | None = None) -> Pipeline:
        resolved = settings or AgentSettings(
            home=tmp_path / f"home-{len(created)}",
            llm_provider="fake",
            embed_provider="fake",
        )
        sender = FakeSender()
        # Seed before composing the container: the output filter snapshots the
        # sensitive values of every patient at construction time.
        resolved.ensure_directories()
        engine = open_engine(resolved.db_path)
        try:
            run_migrations(engine)
            sessions = session_factory(engine)
            if SqlPatientRepo(sessions).by_id("P0007") is None:
                seed(
                    store=SqlSeedStore(sessions),
                    patients=SqlPatientRepo(sessions),
                    appointments=SqlAppointmentRepo(sessions),
                )
        finally:
            engine.dispose()
        container = build_container(
            resolved,
            llm=llm,
            sender=sender,
            parser=parser,
        )
        created.append(container)
        return Pipeline(container=container, sender=sender)

    yield factory
    for container in created:
        container.close()
