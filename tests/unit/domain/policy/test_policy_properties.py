"""Hypothesis properties for the policy engine (T3 acceptance)."""

from __future__ import annotations

import string
from typing import Any

from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, Field

from clinic_email_agent.application.prompts.es import BLOCKED_FALLBACK
from clinic_email_agent.domain.enums import (
    DataClass,
    Intent,
    Language,
    MailCategory,
    Outcome,
    RiskFlag,
    ThreadStatus,
)
from clinic_email_agent.domain.policy.autosend import (
    AutoSendContext,
    AutoSendVerdict,
    evaluate_autosend,
)
from clinic_email_agent.domain.policy.classification import Clearance, strip_above
from clinic_email_agent.domain.policy.decision import DecisionContext, decide
from clinic_email_agent.domain.policy.output_filter import (
    KnownSensitive,
    OutputFilter,
    SensitivePatient,
)

OTHER = SensitivePatient(
    patient_id="P0002",
    full_name="Luis Pérez",
    cedula="2812345679",
    email="luis.perez@paciente.example",
    phone="+593 99 000 1002",
)
VERIFIED = SensitivePatient(
    patient_id="P0007",
    full_name="Ana Torres",
    cedula="2812345678",
    email="ana.torres@paciente.example",
    phone="+593 99 000 1007",
)
FILTER = OutputFilter(
    KnownSensitive.from_sample(
        [OTHER, VERIFIED],
        clinical=("CANARY-P3-P0030", "penicilina"),
        staff_phone="+593 99 000 0777",
        public_contacts=("citas@ceibo-dental.example", "(04) 000-0100"),
    ),
    fallback_text=BLOCKED_FALLBACK,
)

UNVERIFIED = Clearance()
SEPARATORS = ["", " ", "-", ".", "\u200b", "\u00a0"]


class TaggedModel(BaseModel):
    public: str = Field("public", json_schema_extra={"cls": "P0"})
    contact: str = Field("contact", json_schema_extra={"cls": "P1"})
    appointment: str = Field("appointment", json_schema_extra={"cls": "P2"})
    clinical: str = Field("clinical", json_schema_extra={"cls": "P3"})
    internal: str = Field("internal", json_schema_extra={"cls": "P4"})
    untagged: str = "untagged"


def _cedula_with_separators(separators: list[str]) -> str:
    digits = OTHER.cedula
    parts = [digits[0]]
    for index, digit in enumerate(digits[1:], start=1):
        parts.append(separators[index % len(separators)])
        parts.append(digit)
    return "".join(parts)


@given(
    st.text(alphabet=string.ascii_letters + " ", max_size=30),
    st.sampled_from(["CANARY-P3-P0030", "penicilina", "Luis Pérez", "luis.perez@paciente.example"]),
    st.integers(min_value=0, max_value=30),
)
def test_p3_and_p1_canaries_are_never_allowed(
    surrounding: str,
    canary: str,
    position: int,
) -> None:
    index = min(position, len(surrounding))
    body = surrounding[:index] + canary + surrounding[index:]
    verdict = FILTER.check(body, clearance=UNVERIFIED)
    assert verdict.allowed is False
    assert verdict.safe_body == BLOCKED_FALLBACK


@given(st.lists(st.sampled_from(SEPARATORS), min_size=9, max_size=9))
def test_cedula_with_any_separator_mix_is_never_allowed(separators: list[str]) -> None:
    body = f"Mi cédula es {_cedula_with_separators(separators)}."
    assert FILTER.check(body, clearance=UNVERIFIED).allowed is False
    assert FILTER.check(body, clearance=Clearance(verified_patient_id="P0007")).allowed is False


@given(
    st.booleans(),
    st.booleans(),
    st.floats(min_value=0.0, max_value=1.0),
    st.floats(min_value=0.0, max_value=1.0),
    st.lists(st.sampled_from(list(RiskFlag)), max_size=4),
    st.sampled_from(list(DataClass)),
    st.integers(min_value=0, max_value=2),
    st.integers(min_value=0, max_value=2),
    st.sampled_from(list(ThreadStatus)),
    st.sampled_from(list(Language)),
    st.sampled_from(list(Intent)),
)
def test_decide_never_auto_sends_when_a_condition_fails(  # noqa: PLR0917
    account_enabled: bool,
    paused: bool,
    intent_confidence: float,
    retrieval_confidence: float,
    flags: list[RiskFlag],
    draft_class: DataClass,
    proposed_actions: int,
    citations: int,
    thread_status: ThreadStatus,
    language: Language,
    intent: Intent,
) -> None:
    autosend_context = AutoSendContext(
        account_auto_send_enabled=account_enabled,
        auto_send_paused=paused,
        category=MailCategory.REQUEST,
        intent=intent,
        needs_personal_data=False,
        intent_confidence=intent_confidence,
        retrieval_confidence=retrieval_confidence,
        risk_flags=tuple(flags),
        draft_max_class=draft_class,
        proposed_actions=proposed_actions,
        citations=citations,
        thread_status=thread_status,
        language=language,
    )
    verdict = evaluate_autosend(autosend_context)
    result = decide(
        DecisionContext(
            flags=tuple(flags),
            intent=intent,
            thread_status=thread_status,
            draft_classes=(draft_class,),
            proposed_actions=proposed_actions,
            language=language,
            autosend=verdict,
        )
    )
    if not verdict.passed:
        assert result.outcome is not Outcome.AUTO_SEND


@given(
    st.tuples(
        st.lists(st.sampled_from(list(RiskFlag)), max_size=3),
        st.booleans(),
    )
)
def test_decide_never_auto_sends_with_any_risk_flag(
    payload: tuple[list[RiskFlag], bool],
) -> None:
    flags, passed = payload
    autosend = AutoSendVerdict(passed=passed, failed=[] if passed else ["risk_flags"])
    result = decide(DecisionContext(flags=tuple(flags), intent=Intent.PRECIOS, autosend=autosend))
    if flags:
        assert result.outcome is not Outcome.AUTO_SEND


@given(
    st.one_of(st.none(), st.text(min_size=1, max_size=8)),
    st.one_of(st.none(), st.text(min_size=1, max_size=8)),
)
def test_strip_above_never_returns_p3_or_p4(
    verified: str | None,
    guardian: str | None,
) -> None:
    clearance = Clearance(verified_patient_id=verified, guardian_of=guardian)
    for owner in (None, "P0002", "P0007", verified, guardian):
        dumped: dict[str, Any] = strip_above(TaggedModel(), clearance, owner)
        assert set(dumped) <= {"public", "contact", "appointment"}
        assert "clinical" not in dumped
        assert "internal" not in dumped
        assert "untagged" not in dumped
