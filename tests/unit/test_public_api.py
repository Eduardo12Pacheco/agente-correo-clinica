"""Pin the public SDK: ``__all__`` and the signature strings of the facade (S66)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import pytest

import clinic_email_agent
from clinic_email_agent import ClinicMailAgent, DraftView, HandleResult, InboundEmail, create_agent

SNAPSHOT = Path(__file__).resolve().parents[1] / "fixtures" / "public_api.json"
_FACADE_METHODS = (
    "__init__",
    "from_settings",
    "handle_email",
    "stream_email",
    "list_drafts",
    "get_draft",
    "approve_draft",
    "reject_draft",
    "process_directory",
    "verify_audit",
    "close",
)
_PINNED_CLASSES = {
    "ClinicMailAgent": ClinicMailAgent,
    "InboundEmail": InboundEmail,
    "HandleResult": HandleResult,
    "DraftView": DraftView,
}


def _signature(target: Any) -> str:
    return str(inspect.signature(target))


def build_snapshot() -> dict[str, Any]:
    """Return the comparable public API snapshot."""
    signatures: dict[str, str] = {}
    for method in _FACADE_METHODS:
        signatures[f"ClinicMailAgent.{method}"] = _signature(getattr(ClinicMailAgent, method))
    for name, target in _PINNED_CLASSES.items():
        if name == "ClinicMailAgent":
            continue
        signatures[name] = _signature(target)
    signatures["create_agent"] = _signature(create_agent)
    return {
        "version": 1,
        "all": list(clinic_email_agent.__all__),
        "signatures": signatures,
    }


def test_public_api_matches_snapshot(pytestconfig: pytest.Config) -> None:
    actual = build_snapshot()
    if pytestconfig.getoption("--snapshot-update"):
        SNAPSHOT.write_text(
            json.dumps(actual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return
    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert actual == expected


def test_snapshot_detects_a_signature_change(monkeypatch: pytest.MonkeyPatch) -> None:
    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))

    def handle_email(self: ClinicMailAgent, email: bytes) -> None:
        del self, email

    monkeypatch.setattr(ClinicMailAgent, "handle_email", handle_email)
    assert build_snapshot() != expected
