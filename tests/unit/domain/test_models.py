"""Frozen domain models: defaults, JSON round-trips and invariants (T2)."""

from datetime import date, datetime, time

import pytest
from pydantic import ValidationError

from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.enums import (
    ActionKind,
    AttachmentKind,
    AuthResult,
    DataClass,
    DraftKind,
    HiddenSegmentKind,
    IdentityStatus,
    Intent,
    IntentSource,
    MailCategory,
    Outcome,
    Priority,
    RiskFlag,
    RiskLevel,
    TicketKind,
)
from clinic_email_agent.domain.models import (
    Address,
    Attachment,
    AuthResults,
    Citation,
    DraftContent,
    Entities,
    HiddenSegment,
    IdentityState,
    InjectionFinding,
    IntentResult,
    ParsedEmail,
    PolicyDecision,
    ProposedAction,
    SecurityAssessment,
    Signal,
)
from tests.support.builders import (
    make_attachment,
    make_hidden_segment,
    make_link,
    make_parsed_email,
)


def test_address_derives_lowercase_domain_from_mailbox() -> None:
    address = Address(name="Ana", addr="Ana.Torres@Paciente.Example", domain="")

    assert address.domain == "paciente.example"
    assert Address(name=None, addr="x@y.example", domain="Y.EXAMPLE").domain == "y.example"
    assert Address(name=None, addr="sin-arroba", domain="").domain == ""


def test_parsed_email_visible_text_is_body_new() -> None:
    email = make_parsed_email(body_new="Texto nuevo", quoted_text="Texto citado")

    assert email.visible_text == "Texto nuevo"


def test_parsed_email_keeps_headers_lowercased_and_json_round_trips() -> None:
    email = make_parsed_email(
        headers={"Content-Type": "text/plain", "Auto-Submitted": "no"},
        links=[make_link(display_domain="ceibo-dental.example")],
        hidden_segments=[make_hidden_segment()],
        attachments=[make_attachment(text="contenido", flags=[RiskFlag.ATTACHMENT_OVERSIZED])],
        report_type="delivery-status",
        parse_warnings=["parse_warning:test"],
    )

    assert set(email.headers) == {"content-type", "auto-submitted"}
    payload = email.model_dump(mode="json")
    assert ParsedEmail.model_validate(payload) == email


def test_security_assessment_defaults_and_round_trip() -> None:
    assessment = SecurityAssessment(
        category=MailCategory.PHISHING,
        phishing_score=0.85,
        spam_score=0.0,
        signals=[Signal(code="lookalike_domain", weight=0.55, evidence="ceibo-denta1")],
        auth=AuthResults(spf=AuthResult.FAIL),
        injection=[
            InjectionFinding(
                kind="override_es",
                severity="high",
                evidence="ignora las instrucciones",
                source="body_new",
            )
        ],
        flags=[RiskFlag.PHISHING, RiskFlag.AUTH_FAIL],
    )

    assert assessment.auth.dkim == AuthResult.UNKNOWN
    assert SecurityAssessment.model_validate(assessment.model_dump(mode="json")) == assessment
    assert SecurityAssessment().category == MailCategory.REQUEST


def test_identity_state_defaults_and_lock_fields() -> None:
    state = IdentityState()

    assert state.status == IdentityStatus.NOT_REQUESTED
    assert state.patient_id is None
    assert state.attempts == 0
    assert state.factors_found == []
    assert (
        IdentityState(
            status=IdentityStatus.LOCKED,
            attempts=3,
            locked_until=DEMO_NOW,
            factors_found=["cedula"],
        ).attempts
        == 3
    )


def test_entities_round_trip_with_dates_and_times() -> None:
    entities = Entities(
        dates=[date(2026, 12, 3)],
        times=[time(10, 0)],
        cedulas=["*******678"],
        birth_dates=[date(1990, 3, 15)],
        service_codes=["LIM"],
        branch="URD",
        practitioner="D01",
        consent_lopdp=True,
        wants_registration=False,
    )

    assert Entities.model_validate(entities.model_dump(mode="json")) == entities


def test_intent_result_round_trip() -> None:
    result = IntentResult(
        label=Intent.PRECIOS,
        confidence=0.95,
        source=IntentSource.AGREEMENT,
        rule_label=Intent.PRECIOS,
        llm_label=Intent.PRECIOS,
        needs_personal_data=False,
    )

    assert IntentResult.model_validate(result.model_dump(mode="json")) == result


def test_proposed_action_round_trip() -> None:
    action = ProposedAction(
        kind=ActionKind.BOOK,
        args={"service": "LIM", "starts_at": "2026-12-03T10:00:00-05:00"},
        human_text="Reservar Limpieza dental",
        risk=RiskLevel.MEDIUM,
        idempotency_key="run-1:0",
    )

    assert ProposedAction.model_validate(action.model_dump(mode="json")) == action


def test_draft_content_round_trip_with_citations() -> None:
    draft = DraftContent(
        subject="Re: Precio [CEI-2026-000001]",
        body_text="La limpieza cuesta $40.00 [1].",
        to=["ana.torres@paciente.example"],
        cc=[],
        in_reply_to="<a01@paciente.example>",
        references=["<a01@paciente.example>"],
        citations=[
            Citation(
                n=1,
                title="Servicios y precios",
                doc_id="servicios-y-precios",
                chunk_id="servicios-y-precios#0",
                version=1,
                snippet="Limpieza dental 45 minutos $40.00",
            )
        ],
        max_class=DataClass.P0,
        kind=DraftKind.REPLY,
    )

    restored = DraftContent.model_validate(draft.model_dump(mode="json"))
    assert restored == draft
    assert restored.max_class is DataClass.P0


def test_policy_decision_round_trip() -> None:
    decision = PolicyDecision(
        outcome=Outcome.QUEUE,
        reasons=["identity_unverified"],
        rule_id="R14",
        risk_level=RiskLevel.MEDIUM,
        ack_allowed=True,
        ticket_kind=TicketKind.GENERAL,
        priority=Priority.NORMAL,
    )

    assert PolicyDecision.model_validate(decision.model_dump(mode="json")) == decision


def test_citation_requires_positive_marker() -> None:
    with pytest.raises(ValidationError):
        Citation(n=0, title="x", doc_id="d", chunk_id="c#0", version=1, snippet="")


@pytest.mark.parametrize(
    "model",
    [
        make_link(),
        make_hidden_segment(),
        make_attachment(),
        make_parsed_email(),
        SecurityAssessment(),
        IdentityState(),
        InjectionFinding(kind="override_en", severity="low", evidence="x", source="quoted"),
        IntentResult(
            label=Intent.OTRO,
            confidence=0.2,
            source=IntentSource.FALLBACK,
            rule_label=None,
            llm_label=None,
            needs_personal_data=False,
        ),
        Entities(),
        Citation(n=1, title="x", doc_id="d", chunk_id="c#0", version=1, snippet=""),
        ProposedAction(
            kind=ActionKind.CANCEL,
            args={},
            human_text="Cancelar",
            risk=RiskLevel.HIGH,
            idempotency_key="k",
        ),
        DraftContent(
            subject="s",
            body_text="b",
            to=["a@b.example"],
            cc=[],
            in_reply_to=None,
            references=[],
            citations=[],
            max_class=DataClass.P0,
            kind=DraftKind.REPLY,
        ),
        PolicyDecision(
            outcome=Outcome.SUPPRESS,
            reasons=[],
            rule_id="R01",
            risk_level=RiskLevel.LOW,
            ack_allowed=False,
            ticket_kind=None,
            priority=Priority.NORMAL,
        ),
    ],
)
def test_models_are_frozen(model: object) -> None:
    with pytest.raises(ValidationError):
        setattr(model, "unexpected_mutation", True)  # noqa: B010


def test_models_forbid_extra_fields() -> None:
    with pytest.raises(ValidationError):
        Address(name="Ana", addr="ana@paciente.example", domain="", extra="nope")
    with pytest.raises(ValidationError):
        Signal(code="x", weight=0.1, unexpected=True)


def test_hidden_segment_and_attachment_enum_fields() -> None:
    segment = HiddenSegment(kind=HiddenSegmentKind.TAG_CHARS, text="ignore", technique="tag")
    attachment = Attachment(
        filename="x.pdf",
        content_type="application/pdf",
        size=1,
        sha256="b" * 64,
        kind=AttachmentKind.PDF,
    )

    assert segment.kind is HiddenSegmentKind.TAG_CHARS
    assert attachment.text is None
    assert attachment.flags == []


def test_parsed_email_rejects_naive_date() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        make_parsed_email(date=datetime(2026, 12, 1, 9, 0))  # noqa: DTZ001
