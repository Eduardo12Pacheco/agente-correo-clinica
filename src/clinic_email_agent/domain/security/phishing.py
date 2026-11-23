"""Deterministic phishing scoring (D23, S19).

Weights are additive and capped at 1.0. A message is phishing at >= 0.60 and
suspicious (flag ``phishing_suspect``, forced queue) between 0.35 and 0.59.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

from clinic_email_agent.domain.enums import AuthResult, RiskFlag
from clinic_email_agent.domain.models import AuthResults, Link, ParsedEmail, Signal
from clinic_email_agent.domain.security.lookalike import PROTECTED_DOMAINS, lookalike_of

CLINIC_DOMAIN = "ceibo-dental.example"

PHISHING_THRESHOLD = 0.60
SUSPICIOUS_THRESHOLD = 0.35

_MIN_LABELS = 2
_URGENCY_SINGLE_WEIGHT = 0.15
_URGENCY_MULTI_WEIGHT = 0.25
_URGENCY_MULTI_COUNT = 2

CREDENTIAL_PHRASES: tuple[str, ...] = (
    "verifique su cuenta",
    "confirme su contraseña",
    "ingrese sus datos",
    "actualice su información bancaria",
    "clave",
    "cvv",
    "número de tarjeta",
    "verify your account",
    "confirm your password",
)

URGENCY_PHRASES: tuple[str, ...] = (
    "urgente",
    "inmediatamente",
    "en las próximas 24 horas",
    "su cuenta será suspendida",
    "último aviso",
    "act now",
    "account suspended",
)

MONEY_PHRASES: tuple[str, ...] = ("transferencia", "cambio de cuenta", "depósito")

SHORTENER_DOMAINS: frozenset[str] = frozenset(
    {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "cutt.ly", "is.gd", "ow.ly"}
)

DANGEROUS_EXTENSIONS: tuple[str, ...] = (
    "exe",
    "scr",
    "bat",
    "cmd",
    "com",
    "js",
    "jse",
    "vbs",
    "vbe",
    "wsf",
    "jar",
    "lnk",
    "iso",
    "img",
    "msi",
    "hta",
    "html",
    "htm",
    "xhtml",
    "svg",
    "docm",
    "xlsm",
    "pptm",
    "ps1",
    "sh",
    "apk",
)

_AMOUNT_RE = re.compile(r"\$\s?\d|\d+(?:[.,]\d{2})?\s*(?:usd|d[oó]lares)")
_DOUBLE_EXTENSION_RE = re.compile(
    r"\.(?:pdf|docx?|xlsx?|pptx?|jpe?g|png)\."
    r"(?:" + "|".join(DANGEROUS_EXTENSIONS) + r")$",
    re.IGNORECASE,
)
_HOST_IN_TEXT_RE = re.compile(
    r"\b((?:https?://)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,})\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PhishingResult:
    """Score in [0, 1] plus the weighted signals that produced it."""

    score: float
    signals: list[Signal]

    @property
    def is_phishing(self) -> bool:
        return self.score >= PHISHING_THRESHOLD

    @property
    def is_suspicious(self) -> bool:
        return SUSPICIOUS_THRESHOLD <= self.score < PHISHING_THRESHOLD


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _host(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    if "://" not in cleaned:
        cleaned = "//" + cleaned
    parsed = urlsplit(cleaned)
    host = parsed.hostname or ""
    return host.strip().lower().rstrip(".")


def _link_host(link: Link) -> str:
    return (link.domain or _host(link.href)).strip().lower().rstrip(".")


def _display_domain(link: Link) -> str | None:
    if link.display_domain:
        return _host(link.display_domain)
    match = _HOST_IN_TEXT_RE.search(link.text)
    return _host(match.group(1)) if match else None


def _registrable(domain: str) -> str:
    labels = [label for label in domain.strip().lower().rstrip(".").split(".") if label]
    return ".".join(labels[-_MIN_LABELS:]) if len(labels) >= _MIN_LABELS else "".join(labels)


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _labelled_punycode(host: str) -> bool:
    return any(label.startswith("xn--") for label in host.split("."))


def _script_of(char: str) -> str:
    code = ord(char)
    ranges = (
        (0x0041, 0x024F, "latin"),
        (0x0370, 0x03FF, "greek"),
        (0x0400, 0x04FF, "cyrillic"),
        (0x0590, 0x05FF, "hebrew"),
        (0x0600, 0x06FF, "arabic"),
        (0x0900, 0x097F, "devanagari"),
        (0x3040, 0x30FF, "japanese"),
        (0x4E00, 0x9FFF, "han"),
        (0xAC00, 0xD7AF, "hangul"),
    )
    for start, end, name in ranges:
        if start <= code <= end:
            return name
    return "other"


def _mixed_script(label: str) -> bool:
    scripts = {_script_of(char) for char in label if char.isalpha()}
    return len(scripts) > 1


def _punycode_or_mixed_script(host: str) -> bool:
    return _labelled_punycode(host) or any(_mixed_script(label) for label in host.split("."))


def _is_subdomain_trick(host: str) -> bool:
    for protected in PROTECTED_DOMAINS:
        if host.startswith(protected + ".") and _registrable(host) != _registrable(protected):
            return True
    return False


def _dangerous_attachment(parsed: ParsedEmail) -> tuple[bool, float]:
    dangerous = False
    weight = 0.0
    for attachment in parsed.attachments:
        if RiskFlag.DANGEROUS_ATTACHMENT not in attachment.flags:
            continue
        dangerous = True
        candidate = 0.50 if _DOUBLE_EXTENSION_RE.search(attachment.filename) else 0.45
        weight = max(weight, candidate)
    return dangerous, weight


def _sender_and_link_hosts(parsed: ParsedEmail) -> list[tuple[str, str]]:
    hosts: list[tuple[str, str]] = [("from", parsed.from_.domain)]
    if parsed.reply_to is not None:
        hosts.append(("reply_to", parsed.reply_to.domain))
    for index, link in enumerate(parsed.links):
        hosts.append((f"link[{index}]", _link_host(link)))
    return [(source, host) for source, host in hosts if host]


def score_phishing(parsed: ParsedEmail, auth: AuthResults) -> PhishingResult:  # noqa: PLR0912
    """Score a parsed message with the D23 signals."""
    signals: dict[str, Signal] = {}

    def add(code: str, weight: float, evidence: str = "") -> None:
        current = signals.get(code)
        if current is None or weight > current.weight:
            signals[code] = Signal(code=code, weight=weight, evidence=evidence[:160])

    hosts = _sender_and_link_hosts(parsed)
    for _, host in hosts:
        for protected in PROTECTED_DOMAINS:
            match = lookalike_of(host, protected)
            if match is not None:
                add(
                    "lookalike_domain",
                    0.55,
                    f"{match.domain} ~ {match.protected} (d={match.distance})",
                )
                break
    if any(_is_subdomain_trick(host) for _, host in hosts):
        add("subdomain_trick", 0.55, next(host for _, host in hosts if _is_subdomain_trick(host)))
    if any(_punycode_or_mixed_script(host) for _, host in hosts):
        add(
            "punycode_or_mixed_script",
            0.35,
            next(host for _, host in hosts if _punycode_or_mixed_script(host)),
        )

    for link in parsed.links:
        display = _display_domain(link)
        if display is not None and _registrable(display) != _registrable(_link_host(link)):
            add("link_text_mismatch", 0.45, f"{display} != {_link_host(link)}")

    folded_body = _fold(parsed.body_new)
    credential_hits = [phrase for phrase in CREDENTIAL_PHRASES if _fold(phrase) in folded_body]
    if credential_hits:
        add("credential_request", 0.30, credential_hits[0])
    urgency_hits = [phrase for phrase in URGENCY_PHRASES if _fold(phrase) in folded_body]
    if urgency_hits:
        weight = (
            _URGENCY_MULTI_WEIGHT
            if len(urgency_hits) >= _URGENCY_MULTI_COUNT
            else _URGENCY_SINGLE_WEIGHT
        )
        add("urgency_language", weight, ", ".join(urgency_hits))
    if any(result is AuthResult.FAIL for result in (auth.spf, auth.dkim, auth.dmarc)):
        add("auth_fail", 0.35, "Authentication-Results failure")
        if parsed.from_.domain.strip().lower() == CLINIC_DOMAIN:
            add("spoofed_internal_sender", 0.40, parsed.from_.domain)
    money_hit = next((phrase for phrase in MONEY_PHRASES if _fold(phrase) in folded_body), None)
    if money_hit and (_AMOUNT_RE.search(folded_body) or "cuenta bancaria" in folded_body):
        add("money_transfer_request", 0.30, money_hit)

    dangerous, dangerous_weight = _dangerous_attachment(parsed)
    if dangerous:
        add("dangerous_attachment", dangerous_weight, "attachment")

    for link in parsed.links:
        host = _link_host(link)
        if host in SHORTENER_DOMAINS:
            add("shortener_link", 0.15, host)
        if _is_ip(host):
            add("ip_literal_link", 0.30, host)

    reply_to = parsed.reply_to
    if (
        reply_to is not None
        and reply_to.domain
        and parsed.from_.domain
        and _registrable(reply_to.domain) != _registrable(parsed.from_.domain)
    ):
        add("reply_to_mismatch", 0.15, f"{reply_to.domain} != {parsed.from_.domain}")

    ordered = list(signals.values())
    score = min(1.0, sum(signal.weight for signal in ordered))
    return PhishingResult(score=score, signals=ordered)
