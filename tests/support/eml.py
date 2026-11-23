"""Builders that assemble RFC 5322 messages for the MIME tests (T6, D16-D19).

The builders are intentionally small: each one produces a realistic raw message
for one structural case (alternative, mixed, related, nested forward, report).
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Iterable, Mapping
from datetime import datetime
from email import encoders, message_from_bytes, policy
from email.message import EmailMessage, Message
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from clinic_email_agent.domain.clock import DEMO_NOW

DEFAULT_SENDER = "Ana Torres <ana.torres@paciente.example>"
DEFAULT_TO = "citas@ceibo-dental.example"
DEFAULT_SUBJECT = "Consulta sobre una limpieza"


def png_bytes(colour: tuple[int, int, int] = (15, 118, 110)) -> bytes:
    """Return a deterministic 1x1 PNG (no image library needed)."""
    red, green, blue = colour
    raw = bytes((0, red, green, blue))
    compressed = zlib.compress(raw)
    header = b"\x89PNG\r\n\x1a\n"

    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return header + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


def _add_common_headers(
    message: Message,
    *,
    sender: str,
    to: str,
    subject: str,
    date: datetime | None,
    message_id: str | None,
    headers: Mapping[str, str] | None,
) -> Message:
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    if date is not None:
        message["Date"] = date.strftime("%a, %d %b %Y %H:%M:%S %z")
    if message_id is not None:
        message["Message-ID"] = message_id
    for name, value in (headers or {}).items():
        message[name] = value
    return message


def plain_email(
    body: str,
    *,
    sender: str = DEFAULT_SENDER,
    to: str = DEFAULT_TO,
    subject: str = DEFAULT_SUBJECT,
    date: datetime | None = DEMO_NOW,
    message_id: str | None = "<m1@paciente.example>",
    headers: Mapping[str, str] | None = None,
    charset: str = "utf-8",
    transfer_encoding: str | None = None,
) -> bytes:
    """Return a single-part text/plain message."""
    message = EmailMessage()
    message.set_content(body, subtype="plain", charset=charset)
    if transfer_encoding is not None:
        message.replace_header("Content-Transfer-Encoding", transfer_encoding)
    _add_common_headers(
        message,
        sender=sender,
        to=to,
        subject=subject,
        date=date,
        message_id=message_id,
        headers=headers,
    )
    return message.as_bytes(policy=policy.SMTP)


def html_email(
    html: str,
    *,
    text: str | None = None,
    sender: str = DEFAULT_SENDER,
    to: str = DEFAULT_TO,
    subject: str = DEFAULT_SUBJECT,
    date: datetime | None = DEMO_NOW,
    message_id: str | None = "<html1@paciente.example>",
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """Return a text/html-only or multipart/alternative message."""
    if text is None:
        message = EmailMessage()
        message.set_content(html, subtype="html", charset="utf-8")
    else:
        message = EmailMessage()
        message.set_content(text, subtype="plain", charset="utf-8")
        message.add_alternative(html, subtype="html", charset="utf-8")
    _add_common_headers(
        message,
        sender=sender,
        to=to,
        subject=subject,
        date=date,
        message_id=message_id,
        headers=headers,
    )
    return message.as_bytes(policy=policy.SMTP)


def _attachment_part(
    filename: str,
    data: bytes,
    content_type: str,
    *,
    inline: bool = False,
    content_id: str | None = None,
) -> MIMEBase:
    maintype, _, subtype = content_type.partition("/")
    part = MIMEBase(maintype, subtype or "octet-stream")
    part.set_payload(data)
    encoders.encode_base64(part)
    disposition = "inline" if inline else "attachment"
    part.add_header("Content-Disposition", disposition, filename=filename)
    if content_id is not None:
        part.add_header("Content-ID", f"<{content_id}>")
    return part


def mixed_email(
    body: str,
    attachments: Iterable[tuple[str, bytes, str]],
    *,
    sender: str = DEFAULT_SENDER,
    to: str = DEFAULT_TO,
    subject: str = DEFAULT_SUBJECT,
    date: datetime | None = DEMO_NOW,
    message_id: str | None = "<mixed1@paciente.example>",
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """Return multipart/mixed with a text body plus attachments."""
    message = MIMEMultipart("mixed")
    message.attach(MIMEText(body, "plain", "utf-8"))
    for filename, data, content_type in attachments:
        message.attach(_attachment_part(filename, data, content_type))
    _add_common_headers(
        message,
        sender=sender,
        to=to,
        subject=subject,
        date=date,
        message_id=message_id,
        headers=headers,
    )
    return message.as_bytes(policy=policy.SMTP)


def related_email(
    html: str,
    *,
    inline_image: bytes | None = None,
    inline_name: str = "logo.png",
    small: bool = True,
    sender: str = DEFAULT_SENDER,
    to: str = DEFAULT_TO,
    subject: str = DEFAULT_SUBJECT,
    date: datetime | None = DEMO_NOW,
    message_id: str | None = "<related1@paciente.example>",
) -> bytes:
    """Return multipart/related with an inline ``cid:`` image."""
    message = MIMEMultipart("related")
    alternative = MIMEMultipart("alternative")
    alternative.attach(MIMEText("Versión en texto.", "plain", "utf-8"))
    alternative.attach(MIMEText(html, "html", "utf-8"))
    message.attach(alternative)
    if inline_image is not None:
        image = MIMEImage(inline_image, _subtype="png")
        image.add_header("Content-ID", "<logo>")
        image.add_header("Content-Disposition", "inline", filename=inline_name)
        if small:
            image.add_header("Content-Length", str(len(inline_image)))
        message.attach(image)
    _add_common_headers(
        message,
        sender=sender,
        to=to,
        subject=subject,
        date=date,
        message_id=message_id,
        headers=None,
    )
    return message.as_bytes(policy=policy.SMTP)


def nested_forward_email(
    body: str,
    forwarded: bytes,
    *,
    sender: str = DEFAULT_SENDER,
    to: str = DEFAULT_TO,
    subject: str = "RV: precios",
    date: datetime | None = DEMO_NOW,
    message_id: str | None = "<nested1@paciente.example>",
) -> bytes:
    """Return multipart/mixed whose second part is message/rfc822."""
    inner = message_from_bytes(forwarded, policy=policy.default)
    message = MIMEMultipart("mixed")
    message.attach(MIMEText(body, "plain", "utf-8"))
    forwarded_part = MIMEBase("message", "rfc822")
    forwarded_part.attach(inner)
    forwarded_part.add_header("Content-Disposition", "inline")
    message.attach(forwarded_part)
    _add_common_headers(
        message,
        sender=sender,
        to=to,
        subject=subject,
        date=date,
        message_id=message_id,
        headers=None,
    )
    return message.as_bytes(policy=policy.SMTP)


def report_email(
    *,
    sender: str = "Mail Delivery System <mailer-daemon@mail-demo.example>",
    to: str = "citas@ceibo-dental.example",
    subject: str = "Delivery Status Notification (Failure)",
    date: datetime | None = DEMO_NOW,
    message_id: str | None = "<report1@mail-demo.example>",
) -> bytes:
    """Return a multipart/report delivery-status message (bounce, D22)."""
    date_line = date.strftime("%a, %d %b %Y %H:%M:%S %z") if date else ""
    return (
        f"From: {sender}\r\n"
        f"To: {to}\r\n"
        f"Subject: {subject}\r\n"
        f"Date: {date_line}\r\n"
        f"Message-ID: {message_id or ''}\r\n"
        "Return-Path: <>\r\n"
        "MIME-Version: 1.0\r\n"
        "Content-Type: multipart/report; report-type=delivery-status; "
        'boundary="=_report_1"\r\n'
        "\r\n"
        "--=_report_1\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Your message could not be delivered.\r\n"
        "--=_report_1\r\n"
        "Content-Type: message/delivery-status\r\n"
        "\r\n"
        "Final-Recipient: rfc822; ana@paciente.example\r\n"
        "Action: failed\r\n"
        "--=_report_1--\r\n"
    ).encode()
