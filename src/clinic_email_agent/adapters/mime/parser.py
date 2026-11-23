"""Standard-library MIME parser (D16-D19, S9-S14).

The parser is defensive by design: malformed input never raises, oversized
messages raise only ``MessageTooLarge`` before parsing, and every degradation is
recorded in ``parse_warnings``.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email import message_from_bytes, policy
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
from typing import Protocol

from clinic_email_agent.adapters.mime.charset import decode_bytes, decode_header_value
from clinic_email_agent.adapters.mime.html import clean_invisibles, html_to_text
from clinic_email_agent.adapters.mime.pdf import extract_pdf
from clinic_email_agent.adapters.mime.quotes import split_reply
from clinic_email_agent.domain.enums import AttachmentKind, RiskFlag
from clinic_email_agent.domain.errors import MessageTooLarge
from clinic_email_agent.domain.models import Address, Attachment, HiddenSegment, Link, ParsedEmail

_EXPOSED_HEADERS: tuple[str, ...] = (
    "auto-submitted",
    "precedence",
    "list-id",
    "list-unsubscribe",
    "return-path",
    "x-autoreply",
    "x-autorespond",
    "authentication-results",
    "received-spf",
    "content-type",
    "x-failed-recipients",
    "user-agent",
    "x-mailer",
)
_URL_RE = re.compile(r"https?://[^\s<>\"')]+")
_TRAILING_PUNCTUATION = ".,;:!?"
_DANGEROUS_EXTENSIONS: tuple[str, ...] = (
    ".exe",
    ".scr",
    ".bat",
    ".cmd",
    ".com",
    ".js",
    ".jse",
    ".vbs",
    ".vbe",
    ".wsf",
    ".jar",
    ".lnk",
    ".iso",
    ".img",
    ".msi",
    ".hta",
    ".html",
    ".htm",
    ".xhtml",
    ".svg",
    ".docm",
    ".xlsm",
    ".pptm",
    ".ps1",
    ".sh",
    ".apk",
)
_ARCHIVE_EXTENSIONS: tuple[str, ...] = (".zip", ".rar", ".7z", ".tar", ".gz")
_OFFICE_EXTENSIONS: tuple[str, ...] = (
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".odt",
    ".ods",
)
_SIGNATURE_IMAGE_LIMIT = 100 * 1024
_DEFAULT_MAX_MESSAGE_BYTES = 26_214_400
_DEFAULT_MAX_ATTACHMENT_BYTES = 5_242_880
_DEFAULT_MAX_DEPTH = 10
_DEFAULT_MAX_PARTS = 100
_ADDRESS_HEADER_MAX = 64


class ParserSettings(Protocol):
    """Subset of ``AgentSettings`` the parser needs (structural typing)."""

    max_message_bytes: int
    max_attachment_bytes: int


@dataclass
class _Accumulator:
    warnings: list[str] = field(default_factory=list)
    plain_texts: list[str] = field(default_factory=list)
    html_texts: list[str] = field(default_factory=list)
    forwarded_texts: list[str] = field(default_factory=list)
    hidden_segments: list[HiddenSegment] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    report_type: str | None = None
    parts: int = 0
    parts_warned: bool = False
    depth_warned: bool = False


def _joined_header(message: Message, name: str) -> str:
    values = message.get_all(name) or []
    decoded = [decode_header_value(str(value)) for value in values]
    return ", ".join(value for value in decoded if value).strip()


def _first_header(message: Message, name: str) -> str:
    values = message.get_all(name) or []
    if not values:
        return ""
    return decode_header_value(str(values[0])).strip()


def _message_ids(value: str) -> list[str]:
    if not value:
        return []
    identifiers = re.findall(r"<[^>]+>", value)
    if identifiers:
        return [identifier.strip() for identifier in identifiers]
    return [token.strip() for token in value.split() if token.strip()]


def _addresses(value: str) -> list[Address]:
    if not value:
        return []
    addresses: list[Address] = []
    for name, addr in getaddresses([value])[:_ADDRESS_HEADER_MAX]:
        cleaned = addr.strip()
        if not cleaned:
            continue
        display = decode_header_value(name).strip() or None
        addresses.append(Address(name=display, addr=cleaned))
    return addresses


def _received_date(message: Message, received_at: datetime, warnings: list[str]) -> datetime:
    raw = _first_header(message, "Date")
    if not raw:
        warnings.append("bad_date")
        return received_at
    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError, OverflowError):
        warnings.append("bad_date")
        return received_at
    if parsed is None or parsed.tzinfo is None or parsed.utcoffset() is None:
        warnings.append("bad_date")
        return received_at
    return parsed


def _decode_part(part: Message, warnings: list[str]) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        raw = part.get_payload()
        if isinstance(raw, str):
            return raw
        return ""
    data = payload if isinstance(payload, bytes) else str(payload).encode()
    text, part_warnings = decode_bytes(data, part.get_content_charset())
    warnings.extend(f"charset:{warning}" for warning in part_warnings)
    if part.get_param("format") == "flowed":
        text = re.sub(r" \n", "", text)
    return text


def _attachment_kind(filename: str, content_type: str) -> AttachmentKind:  # noqa: PLR0911
    lower = filename.lower()
    if content_type == "application/pdf" or lower.endswith(".pdf"):
        return AttachmentKind.PDF
    if content_type.startswith("image/"):
        return AttachmentKind.IMAGE
    if any(lower.endswith(extension) for extension in _ARCHIVE_EXTENSIONS):
        return AttachmentKind.ARCHIVE
    if any(lower.endswith(extension) for extension in _OFFICE_EXTENSIONS):
        return AttachmentKind.OFFICE
    if lower.endswith((".html", ".htm", ".xhtml")):
        return AttachmentKind.HTML
    if any(lower.endswith(extension) for extension in _DANGEROUS_EXTENSIONS):
        return AttachmentKind.EXECUTABLE
    return AttachmentKind.OTHER


def _is_dangerous(filename: str) -> bool:
    lower = filename.lower()
    return any(lower.endswith(extension) for extension in _DANGEROUS_EXTENSIONS)


def _plain_links(text: str) -> list[Link]:
    links: list[Link] = []
    for match in _URL_RE.finditer(text):
        href = match.group(0).rstrip(_TRAILING_PUNCTUATION)
        host_match = re.match(r"^[a-z][a-z0-9+.-]*://([^/]+)", href, re.IGNORECASE)
        domain = host_match.group(1).lower() if host_match else ""
        links.append(Link(text=href, href=href, domain=domain, display_domain=None))
    return links


class StdlibEmailParser:
    """``EmailParserPort`` implementation over the standard ``email`` package."""

    def __init__(
        self,
        settings: ParserSettings | None = None,
        *,
        max_message_bytes: int | None = None,
        max_attachment_bytes: int | None = None,
        max_depth: int = _DEFAULT_MAX_DEPTH,
        max_parts: int = _DEFAULT_MAX_PARTS,
    ) -> None:
        self._max_message_bytes = (
            max_message_bytes
            if max_message_bytes is not None
            else getattr(settings, "max_message_bytes", _DEFAULT_MAX_MESSAGE_BYTES)
        )
        self._max_attachment_bytes = (
            max_attachment_bytes
            if max_attachment_bytes is not None
            else getattr(settings, "max_attachment_bytes", _DEFAULT_MAX_ATTACHMENT_BYTES)
        )
        self._max_depth = max_depth
        self._max_parts = max_parts

    def parse(self, raw: bytes, *, received_at: datetime) -> ParsedEmail:
        """Parse raw bytes; only ``MessageTooLarge`` escapes this method."""
        if len(raw) > self._max_message_bytes:
            raise MessageTooLarge(
                f"message has {len(raw)} bytes, limit is {self._max_message_bytes}"
            )
        digest = hashlib.sha256(raw).hexdigest()
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            received_at = received_at.replace(tzinfo=UTC)
        acc = _Accumulator()
        try:
            message = message_from_bytes(raw, policy=policy.default)
            return self._build(message, raw=raw, digest=digest, received_at=received_at, acc=acc)
        except MessageTooLarge:
            raise
        except Exception as exc:
            acc.warnings.append(f"parse_error:{type(exc).__name__}")
            return ParsedEmail(
                from_=Address(addr=""),
                date=received_at,
                body_text="",
                body_new="",
                parse_warnings=acc.warnings,
                raw_sha256=digest,
                size=len(raw),
            )

    def _build(
        self,
        message: Message,
        *,
        raw: bytes,
        digest: str,
        received_at: datetime,
        acc: _Accumulator,
    ) -> ParsedEmail:
        self._walk(message, depth=0, forwarded=False, acc=acc)
        from_addresses = _addresses(_joined_header(message, "From"))
        reply_to_addresses = _addresses(_joined_header(message, "Reply-To"))
        to_addresses = _addresses(_joined_header(message, "To"))
        cc_addresses = _addresses(_joined_header(message, "Cc"))
        subject = _joined_header(message, "Subject")
        headers = {
            name: _joined_header(message, name)
            for name in _EXPOSED_HEADERS
            if _joined_header(message, name)
        }
        main_text = "\n\n".join(acc.plain_texts) if acc.plain_texts else "\n\n".join(acc.html_texts)
        main_text, invisible = clean_invisibles(main_text)
        acc.hidden_segments.extend(invisible)
        split = split_reply(main_text)
        forwarded_parts = [part for part in [split.forwarded, *acc.forwarded_texts] if part.strip()]
        links = list(acc.links)
        known = {link.href for link in links}
        for link in _plain_links(main_text):
            if link.href not in known:
                links.append(link)
                known.add(link.href)
        return ParsedEmail(
            message_id=_first_header(message, "Message-ID").strip() or None,
            in_reply_to=_first_header(message, "In-Reply-To").strip() or None,
            references=_message_ids(_joined_header(message, "References"))[:50],
            subject=subject,
            from_=from_addresses[0] if from_addresses else Address(addr=""),
            reply_to=reply_to_addresses[0] if reply_to_addresses else None,
            to=to_addresses,
            cc=cc_addresses,
            date=_received_date(message, received_at, acc.warnings),
            headers=headers,
            body_text=main_text,
            body_new=split.body_new,
            quoted_text=split.quoted,
            forwarded_text="\n\n".join(forwarded_parts),
            signature_text=split.signature,
            links=links,
            hidden_segments=acc.hidden_segments,
            attachments=acc.attachments,
            report_type=acc.report_type,
            parse_warnings=acc.warnings,
            raw_sha256=digest,
            size=len(raw),
        )

    def _walk(  # noqa: PLR0911, PLR0912, PLR0915
        self, part: Message, *, depth: int, forwarded: bool, acc: _Accumulator
    ) -> None:
        content_type = part.get_content_type().lower()
        if content_type == "message/rfc822":
            if depth >= self._max_depth and not acc.depth_warned:
                acc.depth_warned = True
                acc.warnings.append("max_depth_exceeded")
                return
            payload = part.get_payload()
            nested = payload if isinstance(payload, list) else [payload]
            for inner in nested:
                if isinstance(inner, Message):
                    self._walk(inner, depth=depth + 1, forwarded=True, acc=acc)
            return

        if part.is_multipart():
            if depth > self._max_depth:
                if not acc.depth_warned:
                    acc.depth_warned = True
                    acc.warnings.append("max_depth_exceeded")
                return
            if content_type == "multipart/report":
                report_type = part.get_param("report-type")
                if report_type:
                    acc.report_type = str(report_type)
            payload = part.get_payload()
            if isinstance(payload, list):
                for child in payload:
                    if isinstance(child, Message):
                        self._walk(child, depth=depth + 1, forwarded=forwarded, acc=acc)
            return

        acc.parts += 1
        if acc.parts > self._max_parts:
            if not acc.parts_warned:
                acc.parts_warned = True
                acc.warnings.append(f"too_many_parts:{acc.parts}")
            return

        filename = part.get_filename()
        if filename:
            filename = decode_header_value(str(filename))
        disposition = part.get_content_disposition()
        is_attachment = bool(filename) or disposition in {"attachment", "inline"}
        is_inline_image = (
            disposition == "inline"
            and content_type.startswith("image/")
            and part.get("Content-ID") is not None
        )
        if is_attachment:
            data = part.get_payload(decode=True)
            payload = data if isinstance(data, bytes) else b""
            if is_inline_image and len(payload) < _SIGNATURE_IMAGE_LIMIT and not forwarded:
                return
            acc.attachments.append(self._attachment(part, filename, content_type, payload))
            return

        if content_type == "text/plain":
            text, segments = clean_invisibles(_decode_part(part, acc.warnings))
            acc.hidden_segments.extend(segments)
            if forwarded:
                acc.forwarded_texts.append(text)
            else:
                acc.plain_texts.append(text)
        elif content_type == "text/html":
            result = html_to_text(_decode_part(part, acc.warnings))
            acc.warnings.extend(result.warnings)
            acc.hidden_segments.extend(result.hidden_segments)
            acc.links.extend(result.links)
            if forwarded:
                acc.forwarded_texts.append(result.visible_text)
            else:
                acc.html_texts.append(result.visible_text)

    def _attachment(
        self,
        part: Message,
        filename: str | None,
        content_type: str,
        data: bytes,
    ) -> Attachment:
        name = filename or "adjunto"
        kind = _attachment_kind(name, content_type)
        flags: list[RiskFlag] = []
        note: str | None = None
        text: str | None = None
        if len(data) > self._max_attachment_bytes:
            flags.append(RiskFlag.ATTACHMENT_OVERSIZED)
            note = "Adjunto omitido (supera el límite de tamaño)"
        elif kind is AttachmentKind.PDF:
            result = extract_pdf(data)
            text = result.text or None
            note = result.note
        elif kind is AttachmentKind.IMAGE:
            note = "Imagen adjunta omitida (no se analizan imágenes)"
        elif kind in {AttachmentKind.ARCHIVE, AttachmentKind.OFFICE}:
            note = "Archivo no analizado"
        if _is_dangerous(name):
            flags.append(RiskFlag.DANGEROUS_ATTACHMENT)
            note = note or "Extensión peligrosa"
        return Attachment(
            filename=name,
            content_type=content_type or "application/octet-stream",
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            kind=kind,
            text=text,
            note=note,
            flags=flags,
        )
