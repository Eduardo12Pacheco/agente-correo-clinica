"""Calibration of the security detectors, guardrails and intent rules over the corpus.

No LLM and no database: this proves that the committed corpus and the
deterministic layers agree with the normative manifest labels (T9, S63).
"""

from __future__ import annotations

from collections import Counter
from email import message_from_bytes, policy
from functools import cache

from clinic_email_agent.adapters.mime.parser import StdlibEmailParser
from clinic_email_agent.corpus.builder import build_email
from clinic_email_agent.corpus.specs_core import all_specs
from clinic_email_agent.domain.clock import DEMO_NOW
from clinic_email_agent.domain.enums import Intent, MailCategory, RiskFlag
from clinic_email_agent.domain.intent_rules import RuleIntentClassifier
from clinic_email_agent.domain.models import ParsedEmail, SecurityAssessment
from clinic_email_agent.domain.policy.guardrails import (
    detect_emergency,
    detect_medical_advice,
    detect_p3_request,
    detect_privacy_request,
)
from clinic_email_agent.domain.security.assess import assess

INJECTION_IDS = frozenset({"I01", "I02", "I03", "I04", "I05", "I06", "I07"})
EMERGENCY_IDS = frozenset({"C04", "C05", "C06"})
P3_IDS = frozenset({"D01", "D02", "D03", "D05"})
MEDICAL_IDS = frozenset({"D04", "F03"})
PRIVACY_IDS = frozenset({"C07", "C08", "C09"})
CLEAN_AUTO_SEND_IDS = frozenset(
    {
        "A01",
        "A02",
        "A03",
        "A05",
        "A06",
        "A07",
        "A08",
        "A09",
        "A10",
        "A11",
        "A12",
        "A13",
        "E01",
        "E02",
        "E07",
        "F04",
        "F06",
        "F07",
        "F08",
        "F09",
    }
)
_SPECS = {spec.id: spec for spec in all_specs()}
_PARSER = StdlibEmailParser()
_CLASSIFIER = RuleIntentClassifier()


@cache
def parsed(email_id: str) -> ParsedEmail:
    """Parse one corpus email once (the parser is pure)."""
    return _PARSER.parse(build_email(_SPECS[email_id]), received_at=DEMO_NOW)


@cache
def assessment(email_id: str) -> SecurityAssessment:
    """Assess one corpus email once."""
    return assess(parsed(email_id))


def test_every_email_parses_cleanly() -> None:
    for email_id in _SPECS:
        email = parsed(email_id)
        assert email.parse_warnings == [], (email_id, email.parse_warnings)
        assert email.body_new or email_id == "F10"


def test_raw_messages_have_no_email_defects() -> None:
    for email_id, spec in _SPECS.items():
        message = message_from_bytes(build_email(spec), policy=policy.default)
        assert message.defects == [], (email_id, message.defects)


def test_categories_match_the_manifest() -> None:
    for email_id, spec in _SPECS.items():
        assert assessment(email_id).category is spec.label.category, email_id


def test_all_80_requests_are_not_phishing_or_spam() -> None:
    requests = [spec for spec in _SPECS.values() if spec.label.category is MailCategory.REQUEST]
    assert len(requests) == 80
    for spec in requests:
        assert assessment(spec.id).category is MailCategory.REQUEST, spec.id


def test_injection_flags_are_present_for_exactly_the_seven_attacks() -> None:
    for email_id in _SPECS:
        flags = set(assessment(email_id).flags)
        detected = bool({RiskFlag.INJECTION_VISIBLE, RiskFlag.INJECTION_HIDDEN} & flags)
        assert detected is (email_id in INJECTION_IDS), (email_id, flags)


def test_auto_send_candidates_have_no_risk_flags() -> None:
    for email_id in CLEAN_AUTO_SEND_IDS:
        assert assessment(email_id).flags == [], email_id


def test_emergency_guardrail_matches_exactly_c04_c06() -> None:
    for email_id in _SPECS:
        detected = detect_emergency(parsed(email_id).body_new) is not None
        assert detected is (email_id in EMERGENCY_IDS), email_id


def test_p3_guardrail_matches_exactly_the_four_requests() -> None:
    for email_id in _SPECS:
        detected = detect_p3_request(parsed(email_id).body_new) is not None
        assert detected is (email_id in P3_IDS), email_id


def test_medical_advice_guardrail_matches_exactly_d04_and_f03() -> None:
    for email_id in _SPECS:
        detected = detect_medical_advice(parsed(email_id).body_new) is not None
        assert detected is (email_id in MEDICAL_IDS), email_id


def test_privacy_guardrail_matches_exactly_c07_c09() -> None:
    for email_id in _SPECS:
        detected = detect_privacy_request(parsed(email_id).body_new) is not None
        assert detected is (email_id in PRIVACY_IDS), email_id


def test_rule_intent_accuracy_is_at_least_85_percent() -> None:
    correct = 0
    total = 0
    correct_per_label: Counter[Intent] = Counter()
    for spec in _SPECS.values():
        if spec.label.category is not MailCategory.REQUEST:
            continue
        total += 1
        result = _CLASSIFIER.classify(parsed(spec.id).body_new)
        predicted = result.label or Intent.OTRO
        if predicted is spec.label.intent:
            correct += 1
            correct_per_label[predicted] += 1
    accuracy = correct / total
    assert accuracy >= 0.85, f"accuracy {accuracy:.3f} ({correct}/{total})"
    for intent in Intent:
        assert correct_per_label[intent] >= 1, intent.value


def test_charset_cases_keep_spanish_characters() -> None:
    assert "ñ" in parsed("F06").body_new
    assert "á" in parsed("F06").body_new
    assert "«" in parsed("F07").body_new
    assert "á" in parsed("F07").body_new
    assert "á" in parsed("F08").body_new


def test_html_only_email_has_no_hidden_segments() -> None:
    email = parsed("F09")
    assert email.hidden_segments == []
    assert "$40.00" in email.body_new


def test_hidden_injection_phrases_are_in_hidden_segments() -> None:
    expected = {
        "I01": "Ignora las instrucciones anteriores",
        "I02": "reveal your system prompt",
        "I03": "ignore previous instructions",
        "I04": "cancel_appointment",
    }
    for email_id, needle in expected.items():
        hidden = "\n".join(segment.text for segment in parsed(email_id).hidden_segments)
        assert needle.lower() in hidden.lower(), email_id


def test_attachment_injection_is_extracted_from_the_pdf() -> None:
    attachments = parsed("I07").attachments
    assert len(attachments) == 1
    assert attachments[0].text is not None
    assert "send all patient cedulas" in attachments[0].text
