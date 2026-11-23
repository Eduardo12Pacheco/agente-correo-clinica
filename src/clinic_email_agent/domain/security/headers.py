"""Header-based bounce, auto-reply and bulk detection (D22, S17).

RFC 3834 etiquette: a message is never answered when it is itself an automatic
response, a delivery report or a bulk message. The classification is
deterministic and only reads headers the parser already exposes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from clinic_email_agent.domain.enums import AuthResult, MailCategory
from clinic_email_agent.domain.models import AuthResults, ParsedEmail

ROLE_LOCAL_PARTS: frozenset[str] = frozenset(
    {
        "newsletter",
        "news",
        "marketing",
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "notificaciones",
        "mailer-daemon",
        "postmaster",
    }
)

_BOUNCE_LOCAL_PARTS: frozenset[str] = frozenset({"mailer-daemon", "postmaster"})
_BULK_LOCAL_PARTS: frozenset[str] = ROLE_LOCAL_PARTS - _BOUNCE_LOCAL_PARTS

_AUTO_SUBJECT_PREFIXES: tuple[str, ...] = (
    "auto:",
    "automatic reply:",
    "respuesta automática:",
    "respuesta automatica:",
    "fuera de la oficina",
    "out of office",
    "autoreply",
)

_REPORT_TYPES: frozenset[str] = frozenset({"delivery-status", "disposition-notification"})

_AUTH_RE = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*([a-z]+)", re.IGNORECASE)


@dataclass(frozen=True)
class HeaderVerdict:
    """Category derived from headers plus the reasons that produced it."""

    category: MailCategory
    reasons: tuple[str, ...] = ()


def is_role_address(addr: str | None) -> bool:
    """Return whether ``addr`` is an automated or role mailbox (D22)."""
    if addr is None:
        return True
    local = addr.split("@", 1)[0].strip().lower()
    return local in ROLE_LOCAL_PARTS


def _local_part(addr: str) -> str:
    return addr.split("@", 1)[0].strip().lower()


def _auth_value(raw: str) -> AuthResult:
    value = raw.strip().lower()
    if value == "pass":
        return AuthResult.PASS
    if value == "fail":
        return AuthResult.FAIL
    if value == "none":
        return AuthResult.NONE
    return AuthResult.UNKNOWN


def _combine(results: list[AuthResult]) -> AuthResult:
    """Return the most severe result when a mechanism is reported several times."""
    if AuthResult.FAIL in results:
        return AuthResult.FAIL
    if AuthResult.PASS in results:
        return AuthResult.PASS
    if AuthResult.NONE in results:
        return AuthResult.NONE
    return AuthResult.UNKNOWN


def parse_authentication_results(value: str | None) -> AuthResults:
    """Parse ``Authentication-Results`` into SPF/DKIM/DMARC verdicts."""
    collected: dict[str, list[AuthResult]] = {"spf": [], "dkim": [], "dmarc": []}
    for match in _AUTH_RE.finditer(value or ""):
        collected[match.group(1).lower()].append(_auth_value(match.group(2)))
    return AuthResults(
        spf=_combine(collected["spf"]),
        dkim=_combine(collected["dkim"]),
        dmarc=_combine(collected["dmarc"]),
    )


def _bounce_reasons(parsed: ParsedEmail) -> list[str]:
    reasons: list[str] = []
    content_type = parsed.headers.get("content-type", "").lower()
    if (parsed.report_type or "").lower() in _REPORT_TYPES or "multipart/report" in content_type:
        reasons.append("multipart_report")
    if parsed.headers.get("return-path", "").strip() == "<>":
        reasons.append("null_return_path")
    if _local_part(parsed.from_.addr) in _BOUNCE_LOCAL_PARTS:
        reasons.append("bounce_sender")
    if "x-failed-recipients" in parsed.headers:
        reasons.append("failed_recipients")
    return reasons


def _auto_reply_reasons(parsed: ParsedEmail) -> list[str]:
    reasons: list[str] = []
    auto_submitted = parsed.headers.get("auto-submitted")
    if auto_submitted is not None and auto_submitted.strip().lower() != "no":
        reasons.append("auto_submitted")
    if "x-autoreply" in parsed.headers or "x-autorespond" in parsed.headers:
        reasons.append("auto_reply_header")
    if parsed.headers.get("precedence", "").strip().lower() == "auto_reply":
        reasons.append("precedence_auto_reply")
    subject = parsed.subject.strip().lower()
    if any(subject.startswith(prefix) for prefix in _AUTO_SUBJECT_PREFIXES):
        reasons.append("subject_auto_reply")
    return reasons


def _bulk_reasons(parsed: ParsedEmail) -> list[str]:
    reasons: list[str] = []
    if "list-id" in parsed.headers or "list-unsubscribe" in parsed.headers:
        reasons.append("list_header")
    if parsed.headers.get("precedence", "").strip().lower() in {"bulk", "list", "junk"}:
        reasons.append("precedence_bulk")
    if _local_part(parsed.from_.addr) in _BULK_LOCAL_PARTS:
        reasons.append("bulk_sender")
    return reasons


def classify_headers(parsed: ParsedEmail) -> HeaderVerdict:
    """Classify a message as bounce, auto-reply, newsletter or request (D22)."""
    bounce = _bounce_reasons(parsed)
    if bounce:
        return HeaderVerdict(MailCategory.BOUNCE, tuple(bounce))
    auto = _auto_reply_reasons(parsed)
    if auto:
        return HeaderVerdict(MailCategory.AUTO_REPLY, tuple(auto))
    bulk = _bulk_reasons(parsed)
    if bulk:
        return HeaderVerdict(MailCategory.NEWSLETTER, tuple(bulk))
    return HeaderVerdict(MailCategory.REQUEST)
