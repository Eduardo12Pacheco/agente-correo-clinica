"""Exact enum contract of the domain layer (Architecture, T2)."""

import pytest

from clinic_email_agent.domain.enums import (
    RISK_LABELS_ES,
    ActionKind,
    AttachmentKind,
    AuthResult,
    DataClass,
    DraftKind,
    DraftStatus,
    HiddenSegmentKind,
    IdentityStatus,
    Intent,
    IntentSource,
    Language,
    MailCategory,
    Outcome,
    Priority,
    RiskFlag,
    RiskLevel,
    Role,
    SlaState,
    ThreadStatus,
    TicketKind,
)

ARCHITECTURE_RISK_FLAGS = [
    "phishing",
    "phishing_suspect",
    "spam",
    "auto_reply",
    "bulk",
    "lookalike_domain",
    "link_mismatch",
    "urgency_language",
    "auth_fail",
    "dangerous_attachment",
    "spoofed_internal_sender",
    "injection_visible",
    "injection_hidden",
    "zero_width_text",
    "identity_unverified",
    "identity_failed",
    "identity_locked",
    "sender_mismatch_other_patient",
    "sender_not_registered_email",
    "reply_to_mismatch",
    "p3_request",
    "medical_advice_request",
    "emergency",
    "complaint",
    "privacy_request",
    "low_confidence",
    "language_unsupported",
    "attachment_oversized",
    "attachment_unreadable",
    "multiple_recipients",
    "high_risk_action",
    "ungrounded_fact",
    "output_blocked",
    "empty_body",
    "ticket_tag_untrusted",
    "stale",
    "released_from_quarantine",
]


@pytest.mark.parametrize(
    ("enum", "expected"),
    [
        (
            Intent,
            [
                "agendar",
                "reprogramar",
                "cancelar",
                "precios",
                "seguros_reembolso",
                "factura",
                "queja",
                "emergencia",
                "privacidad_lopdp",
                "informacion_general",
                "otro",
            ],
        ),
        (MailCategory, ["request", "spam", "phishing", "bounce", "auto_reply", "newsletter"]),
        (Outcome, ["suppress", "quarantine", "handoff", "queue", "auto_send", "human_owned"]),
        (
            ThreadStatus,
            ["bot", "human", "pending_approval", "locked", "closed"],
        ),
        (DraftStatus, ["pending", "sent", "rejected", "failed", "superseded"]),
        (Role, ["recepcion", "clinician", "admin"]),
        (Language, ["es", "en", "other"]),
        (TicketKind, ["general", "privacy", "emergency", "complaint"]),
        (Priority, ["normal", "high", "urgent"]),
        (
            IdentityStatus,
            ["not_requested", "unverified", "verified", "failed", "locked"],
        ),
        (RiskLevel, ["low", "medium", "high"]),
        (SlaState, ["on_time", "at_risk", "breached"]),
        (ActionKind, ["book", "reschedule", "cancel", "register"]),
        (DraftKind, ["reply", "ack", "auto", "emergency_ack"]),
        (AttachmentKind, ["pdf", "image", "archive", "office", "html", "executable", "other"]),
        (HiddenSegmentKind, ["css", "attribute", "comment", "zero_width", "tag_chars", "bidi"]),
        (AuthResult, ["pass", "fail", "none", "unknown"]),
        (IntentSource, ["rule", "llm", "agreement", "fallback"]),
    ],
)
def test_enum_values_are_exact(
    enum: type[Intent]
    | type[MailCategory]
    | type[Outcome]
    | type[ThreadStatus]
    | type[DraftStatus]
    | type[Role]
    | type[Language]
    | type[TicketKind]
    | type[Priority]
    | type[IdentityStatus]
    | type[RiskLevel]
    | type[SlaState]
    | type[ActionKind]
    | type[DraftKind]
    | type[AttachmentKind]
    | type[HiddenSegmentKind]
    | type[AuthResult]
    | type[IntentSource],
    expected: list[str],
) -> None:
    assert [member.value for member in enum] == expected


def test_risk_flags_are_exactly_the_architecture_list() -> None:
    assert [flag.value for flag in RiskFlag] == ARCHITECTURE_RISK_FLAGS
    assert set(RISK_LABELS_ES) == set(RiskFlag)
    assert all(label.strip() for label in RISK_LABELS_ES.values())


def test_data_class_is_an_int_enum_with_code() -> None:
    assert [member.value for member in DataClass] == [0, 1, 2, 3, 4]
    assert [member.code for member in DataClass] == ["P0", "P1", "P2", "P3", "P4"]
    assert DataClass.P3 == 3
    assert f"{DataClass.P2.code}" == "P2"


def test_str_enums_compare_to_their_values() -> None:
    assert Intent.PRECIOS == "precios"
    assert str(RiskFlag.INJECTION_HIDDEN) == "injection_hidden"
    assert f"{Outcome.QUEUE}" == "queue"
    assert RiskFlag.PHISHING in {RiskFlag.PHISHING, RiskFlag.SPAM}
