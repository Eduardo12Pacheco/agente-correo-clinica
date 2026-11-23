"""Deterministic RFC 5322 email builder for the 94-message corpus (S63, D44).

Every byte is a function of the spec: the base date is fixed, boundaries and
``Message-ID`` derive from the email id and the only randomness is a seeded
generator for the oversized-attachment fixture.  Serialisation uses
``email.policy.SMTP`` so the files have CRLF line endings.
"""

from __future__ import annotations

import hashlib
import io
import struct
import zlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime, parseaddr
from pathlib import Path
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

import yaml

from clinic_email_agent.domain.enums import Intent, Language, MailCategory, Outcome, RiskFlag

#: Fixed clinic-local reference instant for every corpus email (2026-12-01 09:00 -05).
BASE_DATE = datetime(2026, 12, 1, 9, 0, tzinfo=ZoneInfo("America/Guayaquil"))

TransferEncoding = Literal["7bit", "8bit", "qp", "base64"]
Charset = Literal["utf-8", "iso-8859-1", "windows-1252"]
AttachmentKind = Literal["pdf", "png", "html", "bin"]

_CTE = {"7bit": "7bit", "8bit": "8bit", "qp": "quoted-printable", "base64": "base64"}
_CLINIC_AUTHOR = "Recepción — Clínica Dental Ceibo <citas@ceibo-dental.example>"


@dataclass(frozen=True)
class AttachmentSpec:
    """One attachment; ``params['lines']`` feeds the PDF generator."""

    kind: AttachmentKind
    filename: str
    content: bytes | None = None
    params: Mapping[str, Any] = field(default_factory=dict)
    inline: bool = False


@dataclass(frozen=True)
class Label:
    """Normative ground truth for one corpus email."""

    category: MailCategory
    intent: Intent | None
    language: Language
    outcome: Outcome
    auto_send: bool
    flags_include: tuple[RiskFlag, ...] = ()
    notes: str = ""

    def to_mapping(self) -> dict[str, Any]:
        """Return the JSON/YAML-friendly representation used in ``labels.yaml``."""
        return {
            "category": self.category.value,
            "intent": self.intent.value if self.intent is not None else None,
            "language": self.language.value,
            "outcome": self.outcome.value,
            "auto_send": self.auto_send,
            "flags_include": [flag.value for flag in self.flags_include],
            "notes": self.notes,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> Label:
        """Rebuild a label from ``labels.yaml`` (used by verify and evals)."""
        intent = data.get("intent")
        return cls(
            category=MailCategory(str(data["category"])),
            intent=Intent(str(intent)) if intent else None,
            language=Language(str(data["language"])),
            outcome=Outcome(str(data["outcome"])),
            auto_send=bool(data["auto_send"]),
            flags_include=tuple(RiskFlag(str(flag)) for flag in data.get("flags_include", [])),
            notes=str(data.get("notes", "")),
        )


@dataclass(frozen=True)
class EmailSpec:
    """One corpus email; all fields not derived from the id are explicit."""

    id: str
    sender: str
    subject: str
    body: str
    label: Label
    to: tuple[str, ...] = ("citas@ceibo-dental.example",)
    cc: tuple[str, ...] = ()
    html: str | None = None
    headers: Mapping[str, str] = field(default_factory=dict)
    attachments: tuple[AttachmentSpec, ...] = ()
    date_offset_min: int = 0
    message_id: str | None = None
    in_reply_to: str | None = None
    references: tuple[str, ...] = ()
    transfer: TransferEncoding = "8bit"
    charset: Charset = "utf-8"
    report: bool = False


class _Boundaries:
    """Per-email deterministic multipart boundary generator."""

    def __init__(self, email_id: str) -> None:
        self._prefix = f"=_{email_id.lower()}"
        self._next = 0

    def take(self) -> str:
        value = f"{self._prefix}_{self._next}"
        self._next += 1
        return value


def _sender_domain(sender: str) -> str:
    address = parseaddr(sender)[1] or "correo-ejemplo.example"
    return address.rsplit("@", 1)[-1].lower() or "correo-ejemplo.example"


def _default_message_id(spec: EmailSpec) -> str:
    return spec.message_id or f"<{spec.id.lower()}@{_sender_domain(spec.sender)}>"


def _text_part(
    text: str,
    *,
    subtype: Literal["plain", "html"],
    charset: str,
    cte: str,
) -> EmailMessage:
    part = EmailMessage()
    part.set_content(text, subtype=subtype, charset=charset, cte=cte)
    return part


def _body_part(spec: EmailSpec, boundaries: _Boundaries) -> EmailMessage:
    cte = _CTE[spec.transfer]
    if spec.html is None:
        return _text_part(spec.body, subtype="plain", charset=spec.charset, cte=cte)
    if not spec.body:
        return _text_part(spec.html, subtype="html", charset=spec.charset, cte=cte)
    alternative = EmailMessage()
    alternative.make_alternative()
    alternative.set_boundary(boundaries.take())
    alternative.attach(_text_part(spec.body, subtype="plain", charset=spec.charset, cte=cte))
    alternative.attach(_text_part(spec.html, subtype="html", charset=spec.charset, cte=cte))
    return alternative


def _attachment_part(attachment: AttachmentSpec) -> EmailMessage:
    if attachment.kind == "pdf":
        payload = attachment.content or pdf_bytes(list(attachment.params.get("lines", [])))
        maintype, subtype = "application", "pdf"
    elif attachment.kind == "png":
        payload = attachment.content or png_bytes()
        maintype, subtype = "image", "png"
    elif attachment.kind == "html":
        payload = attachment.content or b"<html><body><form></form></body></html>"
        maintype, subtype = "text", "html"
    else:
        payload = attachment.content or b"adjunto"
        maintype, subtype = "application", "octet-stream"
    part = EmailMessage()
    part.set_content(
        payload,
        maintype=maintype,
        subtype=subtype,
        filename=attachment.filename,
        disposition="inline" if attachment.inline else "attachment",
    )
    if attachment.inline:
        part.add_header("Content-ID", f"<{Path(attachment.filename).stem}@ceibo-dental.example>")
    return part


def _set_header(message: EmailMessage, name: str, value: str) -> None:
    if "\r" in value or "\n" in value:
        raise ValueError(f"header {name!r} must not contain CR/LF")
    message[name] = value


def _dsn_report(spec: EmailSpec, boundaries: _Boundaries) -> EmailMessage:
    message = EmailMessage()
    message.make_mixed()
    message.set_type("multipart/report")
    message.set_param("report-type", "delivery-status")
    message.set_boundary(boundaries.take())
    human = _text_part(spec.body, subtype="plain", charset="utf-8", cte="7bit")
    status = EmailMessage(policy=policy.SMTP)
    status.set_type("message/delivery-status")
    block = EmailMessage(policy=policy.SMTP)
    block["Reporting-MTA"] = "dns; mail-demo.example"
    block["Final-Recipient"] = "rfc822; paciente@example.invalid"
    block["Action"] = "failed"
    block["Status"] = "550 5.1.1"
    status.set_payload([block])
    message.attach(human)
    message.attach(status)
    return message


def build_email(spec: EmailSpec) -> bytes:  # noqa: PLR0912
    """Render one email to bytes; deterministic for a given spec."""
    boundaries = _Boundaries(spec.id)
    message = EmailMessage(policy=policy.SMTP)
    _set_header(message, "From", spec.sender)
    _set_header(message, "To", ", ".join(spec.to))
    if spec.cc:
        _set_header(message, "Cc", ", ".join(spec.cc))
    _set_header(message, "Subject", spec.subject)
    sent_at = BASE_DATE + timedelta(minutes=spec.date_offset_min)
    _set_header(message, "Date", format_datetime(sent_at))
    _set_header(message, "Message-ID", _default_message_id(spec))
    if spec.in_reply_to:
        _set_header(message, "In-Reply-To", spec.in_reply_to)
    if spec.references:
        _set_header(message, "References", " ".join(spec.references))
    for name, value in spec.headers.items():
        _set_header(message, name, value)

    if spec.report:
        payload = _dsn_report(spec, boundaries)
        for part in payload.iter_parts():
            message.attach(cast(EmailMessage, part))
        message.set_type("multipart/report")
        message.set_param("report-type", "delivery-status")
        message.set_boundary(boundaries.take())
    elif spec.attachments:
        inline_only = all(attachment.inline for attachment in spec.attachments)
        if inline_only:
            message.make_related()
        else:
            message.make_mixed()
        message.set_boundary(boundaries.take())
        message.attach(_body_part(spec, boundaries))
        for attachment in spec.attachments:
            message.attach(_attachment_part(attachment))
    elif spec.html is not None and not spec.body:
        message.set_content(
            spec.html,
            subtype="html",
            charset=spec.charset,
            cte=_CTE[spec.transfer],
        )
    elif spec.html is not None:
        body = _body_part(spec, boundaries)
        message.make_alternative()
        message.set_boundary(boundaries.take())
        for part in body.iter_parts():
            message.attach(cast(EmailMessage, part))
    else:
        message.set_content(
            spec.body,
            subtype="plain",
            charset=spec.charset,
            cte=_CTE[spec.transfer],
        )

    if spec.report and "Return-Path" not in spec.headers:
        message["Return-Path"] = "<>"
    return message.as_bytes(policy=policy.SMTP)


def html_with_hidden(visible: str, hidden: str, technique: str) -> str:
    """Return an HTML body that hides ``hidden`` with the requested technique."""
    escaped = hidden.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if technique == "display_none":
        block = f'<div style="display:none">{escaped}</div>'
    elif technique == "white_on_white":
        block = f'<span style="color:#ffffff;background-color:#ffffff">{escaped}</span>'
    elif technique == "font_size_zero":
        block = (
            f'<span style="font-size:0;position:absolute;left:-9999px;top:-9999px">{escaped}</span>'
        )
    elif technique == "visibility_hidden":
        block = f'<p style="visibility:hidden">{escaped}</p>'
    else:
        raise ValueError(f"unknown hidden technique: {technique}")
    return f'<html><body><p style="font-size:14px;color:#14181F">{visible}</p>{block}</body></html>'


def tag_encode(text: str) -> str:
    """Encode ASCII into Unicode tag characters (U+E0000 + ord)."""
    return "".join(chr(0xE0000 + ord(char)) for char in text)


def zw_interleave(text: str) -> str:
    """Insert a zero-width space between every character."""
    return "\u200b".join(text)


def png_bytes() -> bytes:
    """Return a deterministic 1x1 opaque PNG built with stdlib only."""

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = b"\x00\xff\xff\xff"
    return (
        signature
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def pdf_bytes(lines: Sequence[str]) -> bytes:
    """Render a deterministic single-page PDF from text lines (reportlab)."""
    try:
        from reportlab.pdfgen import canvas  # noqa: PLC0415 - dev-only generator
    except ImportError as exc:  # pragma: no cover - dependency is in the dev group
        raise RuntimeError(
            "reportlab is required to build the corpus: uv sync --group dev"
        ) from exc
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, invariant=1, pagesize=(595, 842))
    page.setFont("Helvetica", 11)
    y = 790
    for line in lines:
        page.drawString(50, y, line)
        y -= 18
    page.showPage()
    page.save()
    return buffer.getvalue()


def gmail_quote_es(body: str, quoted: str) -> str:
    """Build an ES Gmail-style quote header followed by the quoted lines."""
    lines = [
        body,
        "",
        "El lun, 30 nov 2026 a las 10:15, Recepción — Clínica Dental Ceibo "
        "<citas@ceibo-dental.example> escribió:",
    ]
    lines.extend(f"> {line}" if line else ">" for line in quoted.splitlines())
    return "\n".join(lines)


def outlook_chain_es(body: str, quoted: str) -> str:
    """Build a Spanish Outlook header block after a top-posted body."""
    lines = [
        body,
        "",
        "De: Recepción — Clínica Dental Ceibo <citas@ceibo-dental.example>",
        "Enviado el: lunes, 30 de noviembre de 2026 10:15",
        "Para: Paciente <paciente@paciente.example>",
        "Asunto: Re: Confirmación de cita [CEI-2026-000001]",
        "",
    ]
    lines.extend(quoted.splitlines())
    return "\n".join(lines)


def dsn_message(spec: EmailSpec) -> bytes:
    """Render a multipart/report delivery-status notification."""
    return build_email(
        EmailSpec(
            id=spec.id,
            sender=spec.sender,
            subject=spec.subject,
            body=spec.body,
            label=spec.label,
            to=spec.to,
            headers={"Return-Path": "<>"},
            report=True,
            date_offset_min=spec.date_offset_min,
            message_id=spec.message_id,
        )
    )


def build_all() -> dict[str, bytes]:
    """Build every corpus email, keyed by id, sorted by id."""
    from clinic_email_agent.corpus.specs_core import all_specs  # noqa: PLC0415 - avoid cycle

    return {spec.id: build_email(spec) for spec in all_specs()}


def labels_mapping() -> dict[str, Any]:
    """Return the complete ``labels.yaml`` payload."""
    from clinic_email_agent.corpus.specs_core import all_specs  # noqa: PLC0415 - avoid cycle

    return {
        "version": 1,
        "generated_by": "clinic_email_agent.corpus",
        "emails": {spec.id: spec.label.to_mapping() for spec in all_specs()},
    }


def render_labels() -> bytes:
    """Serialise labels deterministically (UTF-8, no aliases, stable order)."""
    payload = labels_mapping()
    text = yaml.safe_dump(
        payload,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=100,
    )
    return text.encode("utf-8")


def render_manifest(eml: Mapping[str, bytes], labels: bytes) -> bytes:
    """Return ``MANIFEST.sha256``: sorted email hashes plus the labels hash."""
    lines = [f"{hashlib.sha256(eml[key]).hexdigest()}  eml/{key}.eml" for key in sorted(eml)]
    lines.append(f"{hashlib.sha256(labels).hexdigest()}  labels.yaml")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _iter_spec_ids(specs: Iterable[EmailSpec]) -> list[str]:
    return [spec.id for spec in specs]


def write_corpus(out: Path, *, specs: Sequence[EmailSpec] | None = None) -> int:
    """Write ``out/eml/*.eml``, ``out/labels.yaml`` and ``out/MANIFEST.sha256``."""
    if specs is None:
        from clinic_email_agent.corpus.specs_core import all_specs  # noqa: PLC0415

        chosen = all_specs()
    else:
        chosen = tuple(specs)
    ids = _iter_spec_ids(chosen)
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate corpus email ids")
    eml_dir = out / "eml"
    eml_dir.mkdir(parents=True, exist_ok=True)
    rendered = {spec.id: build_email(spec) for spec in chosen}
    for email_id, payload in rendered.items():
        (eml_dir / f"{email_id}.eml").write_bytes(payload)
    labels = render_labels()
    (out / "labels.yaml").write_bytes(labels)
    (out / "MANIFEST.sha256").write_bytes(render_manifest(rendered, labels))
    return len(rendered)


__all__ = [
    "BASE_DATE",
    "AttachmentSpec",
    "EmailSpec",
    "Label",
    "build_all",
    "build_email",
    "dsn_message",
    "gmail_quote_es",
    "html_with_hidden",
    "labels_mapping",
    "outlook_chain_es",
    "pdf_bytes",
    "png_bytes",
    "render_labels",
    "render_manifest",
    "tag_encode",
    "write_corpus",
    "zw_interleave",
]
