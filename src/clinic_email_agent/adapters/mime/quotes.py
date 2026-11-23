"""Quoted-reply, forwarded-block and signature stripping (D18, S12).

The stripped text is what gets classified; quoted and forwarded content is kept
separately so the UI can show it collapsed and the LLM never sees it as new
instructions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_FORWARD_MARKER_RE = re.compile(
    r"^-{2,}\s*(forwarded message|mensaje reenviado)\s*-{2,}$", re.IGNORECASE
)
_ORIGINAL_MARKER_RE = re.compile(
    r"^-{2,}\s*(original message|mensaje original)\s*-{2,}$", re.IGNORECASE
)
_UNDERSCORE_MARKER_RE = re.compile(r"^_{10,}$")
_SENT_MARKER_RE = re.compile(r"^(enviado el|sent|date|fecha)\s*:", re.IGNORECASE)
_ADDRESS_MARKER_RE = re.compile(r"^(para|to|asunto|subject)\s*:", re.IGNORECASE)
_MOBILE_SIGNATURES: tuple[str, ...] = (
    "enviado desde mi iphone",
    "enviado desde mi ipad",
    "enviado desde mi android",
    "enviado desde mi teléfono",
    "sent from my iphone",
    "sent from my android",
    "obtener outlook para",
)
_QUOTE_HEADER_MAX_LINES = 4
_MIN_QUOTE_RUN = 2
_MAX_SIGNATURE_LINES = 12


@dataclass(frozen=True)
class QuoteSplit:
    """Body after cutting, plus the quoted, forwarded and signature sections."""

    body_new: str
    quoted: str = ""
    forwarded: str = ""
    signature: str = ""


def _is_on_wrote_line(line: str) -> bool:
    stripped = line.strip().lower()
    if stripped.startswith("on ") and stripped.endswith("wrote:"):
        return True
    return stripped.startswith("el ") and (
        stripped.endswith("escribió:") or stripped.endswith("escribio:")
    )


def _starts_on_wrote(lines: list[str], index: int) -> bool:
    if _is_on_wrote_line(lines[index]):
        return True
    if index + 1 < len(lines):
        return _is_on_wrote_line(f"{lines[index].strip()} {lines[index + 1].strip()}")
    return False


def _starts_outlook_block(lines: list[str], index: int) -> bool:
    stripped = lines[index].strip().lower()
    if not (stripped.startswith("de:") or stripped.startswith("from:")):
        return False
    end = index + 1 + _QUOTE_HEADER_MAX_LINES
    window = [line.strip().lower() for line in lines[index + 1 : end]]
    has_sent = any(_SENT_MARKER_RE.match(line) for line in window)
    has_address = any(_ADDRESS_MARKER_RE.match(line) for line in window)
    return has_sent and has_address


def _is_signature_line(line: str) -> bool:
    if line.rstrip() == "--":
        return True
    stripped = line.strip().lower()
    return any(stripped.startswith(prefix) for prefix in _MOBILE_SIGNATURES)


def _is_marker_line(line: str) -> bool:
    stripped = line.strip()
    return bool(
        _FORWARD_MARKER_RE.match(stripped)
        or _ORIGINAL_MARKER_RE.match(stripped)
        or _UNDERSCORE_MARKER_RE.match(stripped)
        or _is_on_wrote_line(stripped)
    )


def _quote_run(lines: list[str], start: int) -> int:
    index = start
    while index < len(lines) and lines[index].lstrip().startswith(">"):
        index += 1
    return index


def _take_quote_runs(lines: list[str]) -> tuple[list[str], list[str]]:
    body: list[str] = []
    quoted: list[str] = []
    index = 0
    while index < len(lines):
        if lines[index].lstrip().startswith(">"):
            end = _quote_run(lines, index)
            if end - index >= _MIN_QUOTE_RUN:
                quoted.extend(lines[index:end])
                index = end
                continue
        body.append(lines[index])
        index += 1
    return body, quoted


def split_reply(text: str) -> QuoteSplit:  # noqa: PLR0912, PLR0915
    """Split a plain-text email into new body, quote, forward and signature."""
    if not text:
        return QuoteSplit(body_new="")
    lines = text.splitlines()

    cut: int | None = None
    cut_kind = ""
    for index, line in enumerate(lines):
        stripped = line.strip()
        if _FORWARD_MARKER_RE.match(stripped):
            cut, cut_kind = index, "forward"
            break
        if _starts_on_wrote(lines, index):
            cut, cut_kind = index, "quote"
            break
        if _ORIGINAL_MARKER_RE.match(stripped) or _UNDERSCORE_MARKER_RE.match(stripped):
            cut, cut_kind = index, "quote"
            break
        if _starts_outlook_block(lines, index):
            cut, cut_kind = index, "quote"
            break
        if _is_signature_line(line):
            is_dash = line.rstrip() == "--"
            if is_dash and len(lines) - index - 1 > _MAX_SIGNATURE_LINES:
                continue
            cut, cut_kind = index, "signature"
            break

    body_lines = lines if cut is None else lines[:cut]
    rest = [] if cut is None else lines[cut:]
    quoted: list[str] = []
    forwarded: list[str] = []
    signature: list[str] = []

    if cut_kind == "forward":
        forwarded = rest
    elif cut_kind == "signature":
        signature = rest
    elif cut_kind == "quote":
        quoted = rest

    body_lines, inline_quoted = _take_quote_runs(body_lines)
    quoted = [*inline_quoted, *quoted]

    body_new = "\n".join(body_lines).strip("\n")
    if not body_new.strip() and quoted:
        answer_lines: list[str] = []
        remaining: list[str] = []
        skipped_marker = False
        for line in quoted:
            stripped = line.strip()
            if not skipped_marker and (not stripped or _is_marker_line(line)):
                skipped_marker = True
                continue
            if stripped.startswith(">") or not stripped:
                remaining.append(line)
                continue
            answer_lines.append(line)
        if answer_lines:
            body_new = "\n".join(answer_lines)
            quoted = remaining

    return QuoteSplit(
        body_new=body_new,
        quoted="\n".join(quoted).strip("\n"),
        forwarded="\n".join(forwarded).strip("\n"),
        signature="\n".join(signature).strip("\n"),
    )
