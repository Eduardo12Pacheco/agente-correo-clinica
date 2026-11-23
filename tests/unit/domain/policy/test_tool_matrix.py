"""Tool exposure matrix per identity status (S31, S42, T5)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_email_agent.domain.enums import IdentityStatus
from clinic_email_agent.domain.policy.tool_matrix import (
    ALLOWED_TOOLS,
    P2_TOOLS,
    PUBLIC_TOOLS,
    is_tool_allowed,
    llm_visible_tools,
)

ALL_STATUSES = list(IdentityStatus)


@pytest.mark.parametrize("status", ALL_STATUSES)
def test_public_tools_are_always_available(status: IdentityStatus) -> None:
    assert ALLOWED_TOOLS[status] >= PUBLIC_TOOLS


@pytest.mark.parametrize("status", ALL_STATUSES)
def test_verify_identity_is_never_visible_to_the_llm(status: IdentityStatus) -> None:
    assert "verify_identity" not in llm_visible_tools(status)
    assert "verify_identity" not in ALLOWED_TOOLS[status]


@pytest.mark.parametrize("status", ALL_STATUSES)
def test_emergency_and_handoff_are_always_available(status: IdentityStatus) -> None:
    tools = ALLOWED_TOOLS[status]
    assert "report_emergency" in tools
    assert "request_human" in tools


def test_verified_patient_gets_the_mutating_appointment_tools() -> None:
    tools = ALLOWED_TOOLS[IdentityStatus.VERIFIED]
    assert {
        "get_my_appointments",
        "book_appointment",
        "reschedule_appointment",
        "cancel_appointment",
    } <= tools
    assert "register_patient" not in tools


@pytest.mark.parametrize(
    "status",
    [
        IdentityStatus.NOT_REQUESTED,
        IdentityStatus.UNVERIFIED,
        IdentityStatus.FAILED,
    ],
)
def test_unverified_statuses_can_register_but_not_read_appointments(
    status: IdentityStatus,
) -> None:
    tools = ALLOWED_TOOLS[status]
    assert "register_patient" in tools
    assert not (P2_TOOLS & tools)


def test_locked_status_has_no_registration_or_appointment_tools() -> None:
    tools = ALLOWED_TOOLS[IdentityStatus.LOCKED]
    assert "register_patient" not in tools
    assert not (P2_TOOLS & tools)


@pytest.mark.parametrize("status", ALL_STATUSES)
def test_p2_tools_are_only_visible_after_verification(status: IdentityStatus) -> None:
    visible = llm_visible_tools(status)
    if status is IdentityStatus.VERIFIED:
        assert visible >= P2_TOOLS
    else:
        assert not (P2_TOOLS & visible)


@given(st.sampled_from(ALL_STATUSES))
def test_matrix_properties(status: IdentityStatus) -> None:
    tools = llm_visible_tools(status)
    assert "verify_identity" not in tools
    if status is not IdentityStatus.VERIFIED:
        assert not (P2_TOOLS & tools)
    assert tools >= PUBLIC_TOOLS


@given(st.sampled_from(ALL_STATUSES), st.text(max_size=40))
def test_is_tool_allowed_matches_the_matrix(status: IdentityStatus, tool: str) -> None:
    assert is_tool_allowed(status, tool) is (tool in ALLOWED_TOOLS[status])
