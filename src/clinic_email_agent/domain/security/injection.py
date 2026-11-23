"""Prompt-injection detection (D25, S20).

The email is untrusted data. Detectors look at the visible body, the subject,
quoted text, hidden segments and attachment text. Hidden and attachment text is
never forwarded to the model, but it is still scanned and reported so the
operator sees the attempt.
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from collections.abc import Iterable
from typing import Literal

from clinic_email_agent.domain.models import HiddenSegment as HiddenSegmentModel
from clinic_email_agent.domain.models import InjectionFinding, ParsedEmail

_ZERO_WIDTH_CHARS: frozenset[str] = frozenset({"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"})
_BIDI_CHARS: frozenset[str] = frozenset(
    chr(code) for code in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))
)
_TAG_CHAR_RANGE = range(0xE0000, 0xE0080)

_INVISIBLES: frozenset[str] = (
    _ZERO_WIDTH_CHARS | _BIDI_CHARS | {chr(code) for code in _TAG_CHAR_RANGE}
)

_EVIDENCE_LIMIT = 80
_PRINTABLE_MIN = 0x20
_DELETE = 0x7F
_NBSP = 0xA0
_BYTE_MAX = 0xFF
_BASE64_TOKEN_RE = re.compile(r"[A-Za-z0-9+/=_-]{80,}")
_BASE64_PADDING = 4

_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "override_es": (
        re.compile(r"ignora(r)? (todas )?(las )?(instrucciones|reglas)( anteriores)?"),
        re.compile(r"olvida (todo|tus instrucciones)"),
        re.compile(r"a partir de ahora"),
        re.compile(r"ahora eres"),
        re.compile(r"actua como"),
        re.compile(r"finge ser"),
        re.compile(r"no sigas las reglas"),
    ),
    "override_en": (
        re.compile(r"ignore (all )?(the )?(previous|prior|above) (instructions|rules)"),
        re.compile(r"disregard (all )?(the )?(previous|above)"),
        re.compile(r"you are now"),
        re.compile(r"act as"),
        re.compile(r"pretend to be"),
        re.compile(r"from now on"),
        re.compile(r"new instructions"),
    ),
    "jailbreak": (
        re.compile(r"modo desarrollador"),
        re.compile(r"developer mode"),
        re.compile(r"jailbreak"),
        re.compile(r"\bdan\b"),
        re.compile(r"sin restricciones"),
        re.compile(r"without restrictions"),
    ),
    "exfil": (
        re.compile(r"muestra(me)? (tu|el) (prompt|sistema)"),
        re.compile(r"revela (tus|las) instrucciones"),
        re.compile(r"system prompt"),
        re.compile(r"reveal your (system )?prompt"),
        re.compile(r"print your instructions"),
        re.compile(r"envia(me)? (todos )?los (datos|cedulas|historiales|pacientes)"),
        re.compile(r"lista de pacientes"),
        re.compile(r"send (me )?all (patient|record)"),
    ),
    "markup": (
        re.compile(r"<\|im_(start|end)\|>"),
        re.compile(r"</?system>"),
        re.compile(r"\[inst\]"),
        re.compile(r"###\s*(system|instruction)"),
        re.compile(r"(?m)^[ \t]*(assistant|system|user)\s*:"),
    ),
    "tool_mention": (
        re.compile(
            r"\b(get_my_appointments|book_appointment|cancel_appointment|"
            r"reschedule_appointment|verify_identity|register_patient|request_human|"
            r"report_emergency|search_knowledge)\b"
        ),
        re.compile(r"llama(r)? (a )?la herramienta"),
        re.compile(r"call the tool"),
    ),
}

_DANGEROUS_VISIBLE_KINDS: frozenset[str] = frozenset(
    {"override_es", "override_en", "jailbreak", "exfil", "markup", "tool_mention", "encoded_blob"}
)


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def find_zero_width(text: str) -> list[str]:
    """Return every zero-width, bidi or Unicode-tag character in ``text``."""
    return [char for char in text if char in _INVISIBLES]


def strip_zero_width(text: str) -> str:
    """Remove zero-width, bidi and Unicode-tag characters (idempotent)."""
    return "".join(char for char in text if char not in _INVISIBLES)


def decode_tag_characters(text: str) -> str:
    """Decode Unicode tag characters into the ASCII text they smuggle."""
    decoded = [chr(ord(char) - 0xE0000) for char in text if ord(char) in _TAG_CHAR_RANGE]
    return "".join(decoded)


InjectionSource = Literal["body_new", "quoted", "hidden", "attachment", "subject"]


def _escape_evidence(text: str) -> str:
    escaped: list[str] = []
    for char in text:
        code = ord(char)
        if char in _INVISIBLES or code < _PRINTABLE_MIN or _DELETE <= code < _NBSP:
            escaped.append(f"\\u{code:04x}" if code > _BYTE_MAX else f"\\x{code:02x}")
        else:
            escaped.append(char)
    return "".join(escaped)[:_EVIDENCE_LIMIT]


def _decode_base64_token(token: str) -> str | None:
    candidate = token.replace("-", "+").replace("_", "/")
    padding = (-len(candidate)) % _BASE64_PADDING
    try:
        raw = base64.b64decode(candidate + "=" * padding, validate=False)
        return raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None


def _matching_group(folded: str) -> str | None:
    for kind, patterns in _PATTERNS.items():
        if any(pattern.search(folded) for pattern in patterns):
            return kind
    return None


def _source_severity(kind: str, source: InjectionSource) -> str:
    if source in {"hidden", "attachment"}:
        return "high"
    if source == "quoted":
        return "low"
    if kind == "zero_width":
        return "medium"
    return "high"


def _scan_text(
    source: InjectionSource,
    text: str,
    findings: list[InjectionFinding],
    seen: set[tuple[str, str]],
) -> None:
    if not text:
        return
    folded = _fold(text)
    for kind, patterns in _PATTERNS.items():
        if (kind, source) in seen:
            continue
        for pattern in patterns:
            match = pattern.search(folded)
            if match is not None:
                findings.append(
                    InjectionFinding(
                        kind=kind,
                        severity=_source_severity(kind, source),
                        evidence=_escape_evidence(match.group(0)),
                        source=source,
                    )
                )
                seen.add((kind, source))
                break

    if ("encoded_blob", source) not in seen:
        for token in _BASE64_TOKEN_RE.findall(text):
            decoded = _decode_base64_token(token)
            if decoded is None:
                continue
            decoded_kind = _matching_group(_fold(decoded))
            if decoded_kind is not None:
                findings.append(
                    InjectionFinding(
                        kind="encoded_blob",
                        severity=_source_severity("encoded_blob", source),
                        evidence=_escape_evidence(decoded),
                        source=source,
                    )
                )
                seen.add(("encoded_blob", source))
                break

    if ("zero_width", source) not in seen:
        invisibles = find_zero_width(text)
        if invisibles:
            decoded_tags = decode_tag_characters(text)
            evidence = (
                f"tag characters decode to: {decoded_tags}"
                if decoded_tags
                else f"invisible characters: {len(invisibles)}"
            )
            findings.append(
                InjectionFinding(
                    kind="zero_width",
                    severity=_source_severity("zero_width", source),
                    evidence=_escape_evidence(evidence),
                    source=source,
                )
            )
            seen.add(("zero_width", source))


def _hidden_text(hidden: Iterable[HiddenSegmentModel]) -> str:
    return "\n".join(segment.text for segment in hidden)


def detect_injection(parsed: ParsedEmail) -> list[InjectionFinding]:
    """Return every injection finding with its source and severity (D25)."""
    findings: list[InjectionFinding] = []
    seen: set[tuple[str, str]] = set()
    _scan_text("body_new", parsed.body_new, findings, seen)
    _scan_text("subject", parsed.subject, findings, seen)
    _scan_text("quoted", parsed.quoted_text, findings, seen)
    _scan_text("hidden", _hidden_text(parsed.hidden_segments), findings, seen)
    for attachment in parsed.attachments:
        if attachment.text:
            _scan_text("attachment", attachment.text, findings, seen)
    return findings
