"""Build RFC 5322 messages shared by the simulator and the SMTP sender (S8).

The builder owns header safety (CR/LF rejection), the clinic ``Message-ID``
domain, the ``Re:`` subject rule, the capped ``References`` chain and the
transfer encoding choice. It never logs message content.
"""

from __future__ import annotations

from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime, formataddr, make_msgid

from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.domain.clock import CLINIC_TZ, ensure_aware
from clinic_email_agent.domain.errors import HeaderInjection

CLINIC_DOMAIN = "ceibo-dental.example"
MAX_LINE_LENGTH = 998
_MAX_REFERENCES = 20
_KEEP_LAST = 8

_FORBIDDEN = ("\r", "\n")


def _check(name: str, value: str) -> None:
    if any(marker in value for marker in _FORBIDDEN):
        raise HeaderInjection(f"header value contains CR/LF: {name}")


def _reply_subject(subject: str, *, in_reply_to: str | None) -> str:
    value = subject.strip()
    if not in_reply_to:
        return value
    while True:
        lowered = value.lower()
        for prefix in ("re:", "rv:", "fw:", "fwd:", "reenviado:", "enc:"):
            if lowered.startswith(prefix):
                value = value[len(prefix) :].lstrip()
                break
        else:
            break
    return f"Re: {value}" if value else "Re: su solicitud"


def _capped_references(references: list[str]) -> list[str]:
    if len(references) <= _MAX_REFERENCES:
        return list(references)
    return [references[0], *references[-_KEEP_LAST:]]


def _validate(message: OutgoingMessage) -> None:
    _check("from_addr", message.from_addr)
    if message.from_name is not None:
        _check("from_name", message.from_name)
    _check("subject", message.subject)
    if message.in_reply_to is not None:
        _check("in_reply_to", message.in_reply_to)
    for index, value in enumerate(message.to):
        _check(f"to[{index}]", value)
    for index, value in enumerate(message.cc):
        _check(f"cc[{index}]", value)
    for index, value in enumerate(message.references):
        _check(f"references[{index}]", value)
    for name, value in message.headers.items():
        _check(f"headers[{name}]", name)
        _check(f"headers[{name}]", value)


def _transfer_encoding(body: str) -> str:
    return (
        "quoted-printable"
        if any(len(line) > MAX_LINE_LENGTH for line in body.splitlines())
        else "8bit"
    )


def build_rfc5322(
    message: OutgoingMessage,
    *,
    now: datetime | None = None,
) -> tuple[bytes, str]:
    """Render ``message`` as RFC 5322 bytes and return them with its Message-ID."""
    _validate(message)
    sent_at = ensure_aware(now) if now is not None else datetime.now(tz=CLINIC_TZ)
    message_id = make_msgid(domain=CLINIC_DOMAIN)
    msg = EmailMessage(policy=SMTP)
    msg["From"] = formataddr((message.from_name or "", message.from_addr))
    msg["To"] = ", ".join(message.to)
    if message.cc:
        msg["Cc"] = ", ".join(message.cc)
    msg["Subject"] = _reply_subject(message.subject, in_reply_to=message.in_reply_to)
    msg["Date"] = format_datetime(sent_at)
    msg["Message-ID"] = message_id
    if message.in_reply_to:
        msg["In-Reply-To"] = message.in_reply_to
    references = _capped_references(message.references)
    if references:
        msg["References"] = " ".join(references)
    for name, value in message.headers.items():
        msg[name] = value
    msg.set_content(
        message.body_text,
        subtype="plain",
        charset="utf-8",
        cte=_transfer_encoding(message.body_text),
    )
    return msg.as_bytes(policy=SMTP), message_id


__all__ = ["CLINIC_DOMAIN", "build_rfc5322"]
