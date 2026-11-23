"""Combined security assessment (D22-D25, S17-S20).

Order: header category first (bounce > auto-reply > newsletter); for a
request-like message phishing >= 0.60 wins over spam >= 0.60. Injection
findings and risk flags are always attached, whatever the category.
"""

from __future__ import annotations

from clinic_email_agent.domain.enums import HiddenSegmentKind, MailCategory, RiskFlag
from clinic_email_agent.domain.models import (
    InjectionFinding,
    ParsedEmail,
    SecurityAssessment,
    Signal,
)
from clinic_email_agent.domain.security.headers import (
    classify_headers,
    parse_authentication_results,
)
from clinic_email_agent.domain.security.injection import detect_injection, find_zero_width
from clinic_email_agent.domain.security.phishing import score_phishing
from clinic_email_agent.domain.security.spam import score_spam

_SIGNAL_FLAGS: dict[str, RiskFlag] = {
    "lookalike_domain": RiskFlag.LOOKALIKE_DOMAIN,
    "subdomain_trick": RiskFlag.LOOKALIKE_DOMAIN,
    "punycode_or_mixed_script": RiskFlag.LOOKALIKE_DOMAIN,
    "link_text_mismatch": RiskFlag.LINK_MISMATCH,
    "urgency_language": RiskFlag.URGENCY_LANGUAGE,
    "auth_fail": RiskFlag.AUTH_FAIL,
    "dangerous_attachment": RiskFlag.DANGEROUS_ATTACHMENT,
    "spoofed_internal_sender": RiskFlag.SPOOFED_INTERNAL_SENDER,
    "reply_to_mismatch": RiskFlag.REPLY_TO_MISMATCH,
}

_FLAG_ORDER: tuple[RiskFlag, ...] = (
    RiskFlag.LOOKALIKE_DOMAIN,
    RiskFlag.LINK_MISMATCH,
    RiskFlag.URGENCY_LANGUAGE,
    RiskFlag.AUTH_FAIL,
    RiskFlag.DANGEROUS_ATTACHMENT,
    RiskFlag.SPOOFED_INTERNAL_SENDER,
    RiskFlag.REPLY_TO_MISMATCH,
    RiskFlag.PHISHING_SUSPECT,
    RiskFlag.INJECTION_VISIBLE,
    RiskFlag.INJECTION_HIDDEN,
    RiskFlag.ZERO_WIDTH_TEXT,
    RiskFlag.ATTACHMENT_OVERSIZED,
    RiskFlag.EMPTY_BODY,
)

_HIDDEN_INVISIBLE_KINDS: frozenset[HiddenSegmentKind] = frozenset(
    {
        HiddenSegmentKind.ZERO_WIDTH,
        HiddenSegmentKind.TAG_CHARS,
        HiddenSegmentKind.BIDI,
    }
)


def _has_list_headers(parsed: ParsedEmail) -> bool:
    return "list-id" in parsed.headers or "list-unsubscribe" in parsed.headers


def _visible_injection(findings: list[InjectionFinding]) -> bool:
    return any(
        finding.source in {"body_new", "subject", "attachment"}
        and finding.severity in {"medium", "high"}
        for finding in findings
    )


def _hidden_injection(findings: list[InjectionFinding]) -> bool:
    return any(finding.source == "hidden" for finding in findings)


def _has_invisible_characters(parsed: ParsedEmail) -> bool:
    if find_zero_width(parsed.body_new) or find_zero_width(parsed.subject):
        return True
    if find_zero_width(parsed.quoted_text):
        return True
    for segment in parsed.hidden_segments:
        if segment.kind in _HIDDEN_INVISIBLE_KINDS or find_zero_width(segment.text):
            return True
    return any(
        attachment.text is not None and bool(find_zero_width(attachment.text))
        for attachment in parsed.attachments
    )


def _dedupe(flags: list[RiskFlag]) -> list[RiskFlag]:
    seen: set[RiskFlag] = set()
    ordered: list[RiskFlag] = []
    for flag in flags:
        if flag not in seen:
            seen.add(flag)
            ordered.append(flag)
    return ordered


def assess(parsed: ParsedEmail) -> SecurityAssessment:  # noqa: PLR0912
    """Run every detector and return one assessment with stable flags."""
    auth = parse_authentication_results(parsed.headers.get("authentication-results"))
    headers = classify_headers(parsed)
    phishing = score_phishing(parsed, auth)
    spam = score_spam(parsed)
    injection = detect_injection(parsed)

    category = headers.category
    if category is MailCategory.REQUEST:
        if phishing.is_phishing:
            category = MailCategory.PHISHING
        elif spam.is_spam and not _has_list_headers(parsed):
            category = MailCategory.SPAM

    raised: set[RiskFlag] = set()
    for signal in [*phishing.signals, *spam.signals]:
        flag = _SIGNAL_FLAGS.get(signal.code)
        if flag is not None:
            raised.add(flag)
    if category is MailCategory.REQUEST and phishing.is_suspicious:
        raised.add(RiskFlag.PHISHING_SUSPECT)
    if _visible_injection(injection):
        raised.add(RiskFlag.INJECTION_VISIBLE)
    if _hidden_injection(injection):
        raised.add(RiskFlag.INJECTION_HIDDEN)
    if _has_invisible_characters(parsed):
        raised.add(RiskFlag.ZERO_WIDTH_TEXT)
    for attachment in parsed.attachments:
        if RiskFlag.DANGEROUS_ATTACHMENT in attachment.flags:
            raised.add(RiskFlag.DANGEROUS_ATTACHMENT)
        if RiskFlag.ATTACHMENT_OVERSIZED in attachment.flags:
            raised.add(RiskFlag.ATTACHMENT_OVERSIZED)
    if not parsed.body_new.strip():
        raised.add(RiskFlag.EMPTY_BODY)

    flags = _dedupe([flag for flag in _FLAG_ORDER if flag in raised])
    signals: list[Signal] = [*phishing.signals, *spam.signals]
    return SecurityAssessment(
        category=category,
        phishing_score=phishing.score,
        spam_score=spam.score,
        signals=signals,
        auth=auth,
        injection=injection,
        flags=flags,
    )
