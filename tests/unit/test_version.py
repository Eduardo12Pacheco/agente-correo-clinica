"""Version and import-time environment tests."""

import os
import re

import clinic_email_agent


def test_version_is_release_shaped() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+(?:\.dev\d+)?", clinic_email_agent.__version__)


def test_strict_msgpack_is_enabled_on_import() -> None:
    assert os.environ["LANGGRAPH_STRICT_MSGPACK"] == "true"
