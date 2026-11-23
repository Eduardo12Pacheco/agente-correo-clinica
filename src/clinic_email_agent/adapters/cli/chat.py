"""``clinic-mail chat``: interactive terminal session and script runner (S50, T14)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from importlib import resources
from pathlib import Path

from rich.console import Console

from clinic_email_agent.adapters.cli.render import (
    render_draft,
    render_drafts_table,
    render_run,
)
from clinic_email_agent.application.agent import ClinicMailAgent, DraftView, InboundEmail

_EMAIL_BLOCK = "=== EMAIL ==="
_CMD_BLOCK = "=== CMD ==="
_FIXTURE_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_DRAFT_ARG = 2
_REASON_ARG = 3


class ChatScriptError(ValueError):
    """The script or inline email is malformed."""


@dataclass(frozen=True)
class ScriptAction:
    """One parsed action of a chat script."""

    kind: str
    value: str


def parse_script(text: str) -> list[ScriptAction]:
    """Split a ``=== EMAIL ===`` / ``=== CMD ===`` script into actions."""
    actions: list[ScriptAction] = []
    kind: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        if kind is None:
            buffer = []
            return
        block = "\n".join(buffer).strip("\n")
        if kind == "email":
            if block.strip():
                actions.append(ScriptAction("email", block))
        else:
            for line in block.splitlines():
                command = line.strip()
                if command:
                    actions.append(ScriptAction("cmd", command))
        buffer = []

    for line in text.splitlines():
        if line.strip() == _EMAIL_BLOCK:
            flush()
            kind = "email"
        elif line.strip() == _CMD_BLOCK:
            flush()
            kind = "cmd"
        else:
            buffer.append(line)
    flush()
    return actions


def parse_email_block(block: str) -> InboundEmail:
    """Parse the ``From:/Subject:/Date:`` header block plus body."""
    lines = block.splitlines()
    headers: dict[str, str] = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            break
        if ":" not in line:
            break
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
        index += 1
    body = "\n".join(lines[index:]).strip("\n")
    sender = headers.get("from")
    if not sender:
        raise ChatScriptError("the email block needs a From: header")
    to = [item.strip() for item in headers.get("to", "").split(",") if item.strip()]
    parsed_date: datetime | None = None
    if headers.get("date"):
        try:
            candidate = parsedate_to_datetime(headers["date"])
            if candidate.tzinfo is not None and candidate.utcoffset() is not None:
                parsed_date = candidate
        except (TypeError, ValueError):
            parsed_date = None
    extra = {
        name: value
        for name, value in headers.items()
        if name not in {"from", "to", "subject", "date"}
    }
    return InboundEmail(
        from_=sender,
        to=to or ["citas@ceibo-dental.example"],
        subject=headers.get("subject", ""),
        body=body,
        headers=extra,
        date=parsed_date,
    )


def fixture_bytes(fixture_id: str) -> bytes:
    """Load ``corpus/eml/<id>.eml`` from package data or the source checkout."""
    if not _FIXTURE_RE.match(fixture_id):
        raise ChatScriptError(f"invalid fixture id: {fixture_id}")
    resource = resources.files("clinic_email_agent").joinpath(
        "sample_data", "corpus", "eml", f"{fixture_id}.eml"
    )
    try:
        return resource.read_bytes()
    except (FileNotFoundError, ModuleNotFoundError):
        pass
    repo_corpus = Path(__file__).resolve().parents[4] / "corpus" / "eml" / f"{fixture_id}.eml"
    if not repo_corpus.is_file():
        raise ChatScriptError(f"fixture not found: {fixture_id}")
    return repo_corpus.read_bytes()


def _run_email(agent: ClinicMailAgent, console: Console, email: bytes | InboundEmail) -> str:
    result = agent.handle_email(email)
    render_run(console, agent.container, result, raw=email if isinstance(email, bytes) else None)
    return result.outcome


def _run_command(  # noqa: PLR0911, PLR0912 - one branch per slash command
    agent: ClinicMailAgent, console: Console, command: str
) -> bool:
    """Execute one slash command; return ``False`` when the session ends."""
    parts = command.split()
    if not parts:
        return True
    name = parts[0].lower()
    if name == "/quit":
        return False
    if name == "/drafts":
        render_drafts_table(console, agent.list_drafts())
        return True
    if name == "/fixture":
        if len(parts) != _DRAFT_ARG:
            console.print("[red]usage: /fixture A01[/red]")
            return True
        _run_email(agent, console, fixture_bytes(parts[1]))
        return True
    if name == "/show":
        if len(parts) != _DRAFT_ARG:
            console.print("[red]usage: /show <draft-id>[/red]")
            return True
        render_draft(console, _draft(agent, parts[1]))
        return True
    if name == "/approve":
        if len(parts) != _DRAFT_ARG:
            console.print("[red]usage: /approve <draft-id>[/red]")
            return True
        draft = agent.approve_draft(parts[1], "recepcion")
        console.print(f"[green]draft {draft.id[:8]} {draft.status.value}[/green]")
        return True
    if name == "/reject":
        if len(parts) < _REASON_ARG:
            console.print("[red]usage: /reject <draft-id> <reason>[/red]")
            return True
        draft = agent.reject_draft(parts[1], "recepcion", " ".join(parts[2:]))
        console.print(f"[yellow]draft {draft.id[:8]} {draft.status.value}[/yellow]")
        return True
    if name == "/edit":
        if len(parts) < _REASON_ARG:
            console.print("[red]usage: /edit <draft-id> <text>[/red]")
            return True
        draft = _draft(agent, parts[1])
        revision = agent.container.draft_service.save_revision(
            draft.id, user="recepcion", body_text=" ".join(parts[2:])
        )
        console.print(f"[green]draft {draft.id[:8]} revision {revision.revision}[/green]")
        return True
    console.print(f"[red]unknown command: {name}[/red]")
    return True


def _draft(agent: ClinicMailAgent, draft_id: str) -> DraftView:
    try:
        return agent.get_draft(draft_id)
    except KeyError as error:
        raise ChatScriptError(f"draft not found: {draft_id}") from error


def run_interactive(agent: ClinicMailAgent, console: Console) -> int:
    """Read emails and slash commands from stdin until EOF or ``/quit``."""
    console.print(
        "[dim]Paste an email (From:/Subject: headers, blank line, body) and finish "
        "with a line containing only '.'; use /fixture A01 or /quit.[/dim]"
    )
    buffer: list[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if not buffer and line.startswith("/"):
            if not _run_command(agent, console, line):
                return 0
            continue
        if line.strip() == "." and buffer:
            try:
                email = parse_email_block("\n".join(buffer))
            except ChatScriptError as error:
                console.print(f"[red]{error}[/red]")
            else:
                _run_email(agent, console, email)
            buffer = []
            continue
        buffer.append(line)
    return 0


def run_script(agent: ClinicMailAgent, console: Console, text: str) -> int:
    """Execute a scripted chat session; return a process exit code."""
    for action in parse_script(text):
        try:
            if action.kind == "email":
                _run_email(agent, console, parse_email_block(action.value))
            elif not _run_command(agent, console, action.value):
                break
        except ChatScriptError as error:
            console.print(f"[red]{error}[/red]")
            return 1
        except Exception as error:
            console.print(f"[red]{type(error).__name__}: {error}[/red]")
            return 1
    return 0


__all__ = [
    "ChatScriptError",
    "fixture_bytes",
    "parse_email_block",
    "parse_script",
    "run_interactive",
    "run_script",
]
