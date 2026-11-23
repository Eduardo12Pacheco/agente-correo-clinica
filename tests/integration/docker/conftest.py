"""GreenMail lifecycle for the docker-marked tests (S3, D41)."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from tests.support.greenmail import compose_down, compose_up, wait_ready

_ENABLED = os.environ.get("CLINIC_RUN_DOCKER_TESTS") == "1"


@pytest.fixture(scope="session", autouse=True)
def greenmail_service() -> Iterator[None]:
    if not _ENABLED:
        pytest.skip("set CLINIC_RUN_DOCKER_TESTS=1 to run GreenMail tests")
    compose_down()
    compose_up()
    wait_ready()
    try:
        yield
    finally:
        compose_down()
