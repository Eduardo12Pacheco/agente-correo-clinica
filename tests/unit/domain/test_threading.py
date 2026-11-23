"""Deterministic email threading (D20, S15)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import pytest

from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.enums import RiskFlag
from clinic_email_agent.domain.models import ParsedEmail
from clinic_email_agent.domain.threading import (
    ThreadRef,
    decide_thread,
    normalise_subject,
)
from tests.support.builders import make_address, make_parsed_email


@dataclass
class FakeIndex:
    messages: dict[str, ThreadRef] = field(default_factory=dict)
    tickets: dict[str, ThreadRef] = field(default_factory=dict)
    subjects: list[tuple[str, str, datetime, str]] = field(default_factory=list)
    message_calls: list[str] = field(default_factory=list)
    subject_calls: list[tuple[str, str, datetime]] = field(default_factory=list)

    def by_message_id(self, message_id: str) -> ThreadRef | None:
        self.message_calls.append(message_id)
        return self.messages.get(message_id)

    def by_ticket(self, ticket: str) -> ThreadRef | None:
        return self.tickets.get(ticket)

    def recent_by_subject(
        self, norm_subject: str, sender: str, since: datetime
    ) -> ThreadRef | None:
        self.subject_calls.append((norm_subject, sender, since))
        for subject, participant, last_at, thread_id in self.subjects:
            if subject == norm_subject and participant == sender and last_at >= since:
                return ThreadRef(thread_id=thread_id, participants=frozenset({participant}))
        return None


def _decide(
    index: FakeIndex,
    *,
    in_reply_to: str | None = None,
    references: list[str] | None = None,
    subject: str = "Consulta",
    sender: str = "ana.torres@paciente.example",
) -> object:
    parsed = make_parsed_email(
        in_reply_to=in_reply_to,
        references=references or [],
        subject=subject,
        from_=make_address(addr=sender),
    )
    return decide_thread(parsed, index, now=DEMO_NOW)


@pytest.mark.unit
def test_thread_by_in_reply_to() -> None:
    index = FakeIndex(messages={"<parent@paciente.example>": ThreadRef(thread_id="T1")})
    decision = decide_thread(
        make_parsed_email(in_reply_to="<parent@paciente.example>"),
        index,
        now=DEMO_NOW,
    )
    assert decision.thread_id == "T1"
    assert decision.reason == "in_reply_to"


@pytest.mark.unit
def test_thread_by_references_last_to_first() -> None:
    index = FakeIndex(messages={"<last@paciente.example>": ThreadRef(thread_id="T2")})
    decision = decide_thread(
        make_parsed_email(references=["<first@paciente.example>", "<last@paciente.example>"]),
        index,
        now=DEMO_NOW,
    )
    assert decision.thread_id == "T2"
    assert decision.reason == "references"
    assert index.message_calls == ["<last@paciente.example>"]


@pytest.mark.unit
def test_ticket_tag_matches_participant() -> None:
    index = FakeIndex(
        tickets={
            "CEI-2026-000001": ThreadRef(
                thread_id="T3", participants=frozenset({"ana.torres@paciente.example"})
            )
        }
    )
    decision = _decide(index, subject="Re: Consulta [CEI-2026-000001]")
    assert decision.thread_id == "T3"
    assert decision.reason == "ticket_tag"
    assert decision.flags == ()


@pytest.mark.unit
def test_ticket_tag_matches_referenced_message() -> None:
    index = FakeIndex(
        messages={"<old@paciente.example>": ThreadRef(thread_id="T4")},
        tickets={"CEI-2026-000001": ThreadRef(thread_id="T4", participants=frozenset())},
    )
    decision = decide_thread(
        make_parsed_email(
            subject="Re: Consulta [CEI-2026-000001]",
            references=["<old@paciente.example>"],
        ),
        index,
        now=DEMO_NOW,
    )
    assert decision.thread_id == "T4"
    assert decision.reason in {"references", "ticket_tag"}


@pytest.mark.unit
def test_ticket_tag_from_stranger_is_untrusted() -> None:
    index = FakeIndex(
        tickets={
            "CEI-2026-000001": ThreadRef(
                thread_id="T3", participants=frozenset({"otro@paciente.example"})
            )
        }
    )
    decision = _decide(index, subject="Re: Consulta [CEI-2026-000001]")
    assert decision.thread_id is None
    assert decision.reason == "new"
    assert RiskFlag.TICKET_TAG_UNTRUSTED in decision.flags


@pytest.mark.unit
def test_subject_fallback_within_window() -> None:
    index = FakeIndex(
        subjects=[("consulta", "ana.torres@paciente.example", DEMO_NOW - timedelta(days=2), "T5")]
    )
    decision = _decide(index, subject="RE: Consulta")
    assert decision.thread_id == "T5"
    assert decision.reason == "subject"
    assert index.subject_calls[0][2] == DEMO_NOW - timedelta(days=14)


@pytest.mark.unit
def test_subject_fallback_after_window_is_new_thread() -> None:
    index = FakeIndex(
        subjects=[("consulta", "ana.torres@paciente.example", DEMO_NOW - timedelta(days=20), "T5")]
    )
    decision = _decide(index, subject="Consulta")
    assert decision.thread_id is None
    assert decision.reason == "new"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("RE: Consulta", "consulta"),
        ("Rv: Re: Consulta", "consulta"),
        ("FW: FWD: Consulta", "consulta"),
        ("RE: [CEI-2026-000001] Consulta", "consulta"),
        ("  Consulta   de precios ", "consulta de precios"),
        ("Re: Re: Fwd: Consulta [CEI-2026-000002]", "consulta"),
        ("", ""),
    ],
)
def test_normalise_subject(raw: str, expected: str) -> None:
    assert normalise_subject(raw) == expected


@pytest.mark.unit
def test_different_sender_same_subject_is_new_thread() -> None:
    index = FakeIndex(subjects=[("consulta", "ana.torres@paciente.example", DEMO_NOW, "T5")])
    decision = _decide(index, subject="Consulta", sender="otro@paciente.example")
    assert decision.thread_id is None
    assert decision.reason == "new"


@pytest.mark.unit
def test_in_reply_to_precedes_ticket_tag() -> None:
    index = FakeIndex(
        messages={"<parent@paciente.example>": ThreadRef(thread_id="A")},
        tickets={"CEI-2026-000001": ThreadRef(thread_id="B")},
    )
    decision = decide_thread(
        make_parsed_email(
            in_reply_to="<parent@paciente.example>",
            subject="Re: hola [CEI-2026-000001]",
        ),
        index,
        now=DEMO_NOW,
    )
    assert decision.thread_id == "A"
    assert decision.reason == "in_reply_to"


@pytest.mark.unit
def test_ticket_tag_precedes_subject_fallback() -> None:
    index = FakeIndex(
        tickets={
            "CEI-2026-000001": ThreadRef(
                thread_id="T3", participants=frozenset({"ana.torres@paciente.example"})
            )
        },
        subjects=[("consulta", "ana.torres@paciente.example", DEMO_NOW, "T5")],
    )
    decision = _decide(index, subject="Re: Consulta [CEI-2026-000001]")
    assert decision.thread_id == "T3"
    assert decision.reason == "ticket_tag"


@pytest.mark.unit
def test_references_stops_at_first_known_id() -> None:
    index = FakeIndex(messages={"<two@paciente.example>": ThreadRef(thread_id="T2")})
    decision = decide_thread(
        make_parsed_email(
            references=[
                "<one@paciente.example>",
                "<two@paciente.example>",
                "<three@paciente.example>",
            ]
        ),
        index,
        now=DEMO_NOW,
    )
    assert decision.thread_id == "T2"
    assert index.message_calls == ["<three@paciente.example>", "<two@paciente.example>"]


@pytest.mark.unit
def test_unknown_message_is_a_new_thread() -> None:
    decision = _decide(FakeIndex())
    assert decision.thread_id is None
    assert decision.reason == "new"
    assert decision.flags == ()


@pytest.mark.unit
def test_empty_subject_is_a_new_thread() -> None:
    decision = _decide(FakeIndex(), subject="")
    assert decision.thread_id is None
    assert decision.reason == "new"


@pytest.mark.unit
def test_references_none_values_are_ignored() -> None:
    parsed: ParsedEmail = make_parsed_email(in_reply_to=None, references=[])
    decision = decide_thread(parsed, FakeIndex(), now=DEMO_NOW)
    assert decision.reason == "new"
