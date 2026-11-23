"""Tool registry: the 13 tools, exposure matrix and typed specs (S42)."""

from __future__ import annotations

import pytest

from clinic_email_agent.application.tools.registry import (
    TOOL_DEFINITIONS,
    get_tool,
    llm_specs,
)
from clinic_email_agent.domain.enums import IdentityStatus

EXPECTED = {
    "search_knowledge",
    "get_clinic_info",
    "list_services",
    "get_price",
    "find_available_slots",
    "verify_identity",
    "register_patient",
    "get_my_appointments",
    "book_appointment",
    "reschedule_appointment",
    "cancel_appointment",
    "request_human",
    "report_emergency",
}
MUTATING = {
    "register_patient",
    "book_appointment",
    "reschedule_appointment",
    "cancel_appointment",
}


def test_registry_has_exactly_the_thirteen_tools() -> None:
    assert set(TOOL_DEFINITIONS) == EXPECTED
    assert len(TOOL_DEFINITIONS) == 13


def test_every_definition_is_complete() -> None:
    for name, definition in TOOL_DEFINITIONS.items():
        assert definition.name == name
        assert definition.description
        assert definition.args_model.__name__.endswith("Args")
        assert definition.result_model.__name__.endswith("Result")
        assert definition.risk in {"low", "medium", "high"}


@pytest.mark.parametrize("name", sorted(MUTATING))
def test_mutating_tools_are_marked(name: str) -> None:
    assert TOOL_DEFINITIONS[name].mutating is True


def test_verify_identity_is_hidden_from_the_llm() -> None:
    assert TOOL_DEFINITIONS["verify_identity"].llm_visible is False
    assert all(spec.name != "verify_identity" for spec in llm_specs(IdentityStatus.VERIFIED))


def test_verified_identity_sees_p2_tools() -> None:
    names = {spec.name for spec in llm_specs(IdentityStatus.VERIFIED)}
    assert {"get_my_appointments", "book_appointment", "cancel_appointment"} <= names
    assert "register_patient" not in names


def test_unverified_identity_does_not_see_p2_tools() -> None:
    names = {spec.name for spec in llm_specs(IdentityStatus.UNVERIFIED)}
    assert "register_patient" in names
    assert "get_my_appointments" not in names
    assert "book_appointment" not in names


def test_locked_identity_sees_only_always_tools() -> None:
    names = {spec.name for spec in llm_specs(IdentityStatus.LOCKED)}
    assert "register_patient" not in names
    assert "search_knowledge" in names
    assert "report_emergency" in names


def test_specs_are_sorted_and_typed() -> None:
    names = [spec.name for spec in llm_specs(IdentityStatus.VERIFIED)]
    assert names == sorted(names)
    for spec in llm_specs(IdentityStatus.VERIFIED):
        assert spec.parameters["type"] == "object"


def test_unknown_tool_is_none() -> None:
    assert get_tool("get_clinical_record") is None
