"""Fixtures shared by the persistence repository tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from clinic_email_agent.adapters.persistence import repositories
from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)

TZ = ZoneInfo("America/Guayaquil")
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = open_engine(tmp_path / "clinic.sqlite")
    run_migrations(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def sessions(engine: Engine) -> sessionmaker[Session]:
    return session_factory(engine)


@pytest.fixture
def patients(sessions: sessionmaker[Session]) -> repositories.SqlPatientRepo:
    return repositories.SqlPatientRepo(sessions)


@pytest.fixture
def appointments(sessions: sessionmaker[Session]) -> repositories.SqlAppointmentRepo:
    return repositories.SqlAppointmentRepo(sessions)


@pytest.fixture
def threads(sessions: sessionmaker[Session]) -> repositories.SqlThreadRepo:
    return repositories.SqlThreadRepo(sessions)


@pytest.fixture
def messages(sessions: sessionmaker[Session]) -> repositories.SqlMessageRepo:
    return repositories.SqlMessageRepo(sessions)


@pytest.fixture
def tickets(engine: Engine, sessions: sessionmaker[Session]) -> repositories.SqlTicketRepo:
    return repositories.SqlTicketRepo(sessions, engine)


@pytest.fixture
def drafts(sessions: sessionmaker[Session]) -> repositories.SqlDraftRepo:
    return repositories.SqlDraftRepo(sessions)


@pytest.fixture
def analyses(sessions: sessionmaker[Session]) -> repositories.SqlAnalysisRepo:
    return repositories.SqlAnalysisRepo(sessions)


@pytest.fixture
def accounts(sessions: sessionmaker[Session]) -> repositories.SqlAccountRepo:
    return repositories.SqlAccountRepo(sessions)


@pytest.fixture
def settings(sessions: sessionmaker[Session]) -> repositories.SqlSettingsRepo:
    return repositories.SqlSettingsRepo(sessions)


@pytest.fixture
def users(sessions: sessionmaker[Session]) -> repositories.SqlUserRepo:
    return repositories.SqlUserRepo(sessions)


@pytest.fixture
def traces(sessions: sessionmaker[Session]) -> repositories.SqlTraceRepo:
    return repositories.SqlTraceRepo(sessions)


@pytest.fixture
def auto_sends(sessions: sessionmaker[Session]) -> repositories.SqlAutoSendLogRepo:
    return repositories.SqlAutoSendLogRepo(sessions)


@pytest.fixture
def evals(sessions: sessionmaker[Session]) -> repositories.SqlEvalRepo:
    return repositories.SqlEvalRepo(sessions)
