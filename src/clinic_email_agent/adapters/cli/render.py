"""Rich renderers for the terminal product (T14, S49/S50).

Rendering is deliberately separate from command logic so every panel can be
tested through the CLI without a browser. Output is English-labelled (CLI
messages) with the Spanish clinic content inside.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from clinic_email_agent.application.agent import DraftView, HandleResult
from clinic_email_agent.domain.enums import RISK_LABELS_ES, RiskFlag


def _analysis(container: Any, message_id: str) -> Any | None:
    if not message_id:
        return None
    return container.analyses.by_message_id(message_id)


def _parsed(container: Any, raw: bytes | None) -> Any | None:
    if raw is None:
        return None
    try:
        return container.deps.parser.parse(raw, received_at=container.clock.now())
    except Exception:
        return None


def _flags_text(values: list[str]) -> str:
    if not values:
        return "—"
    labels: list[str] = []
    for value in values:
        try:
            labels.append(RISK_LABELS_ES[RiskFlag(value)])
        except ValueError:
            labels.append(value)
    return ", ".join(labels)


def render_run(
    console: Console,
    container: Any,
    result: HandleResult,
    *,
    raw: bytes | None = None,
) -> None:
    """Print the eight panels of one processed email."""
    analysis = _analysis(container, result.message_id)
    parsed = _parsed(container, raw)
    message = container.messages.by_id(result.message_id) if result.message_id else None

    if parsed is not None:
        header = (
            f"[bold]From:[/bold] {parsed.from_.addr}\n"
            f"[bold]To:[/bold] {', '.join(item.addr for item in parsed.to) or '—'}\n"
            f"[bold]Subject:[/bold] {parsed.subject or '—'}\n"
            f"[bold]Date:[/bold] {parsed.date.isoformat()}\n\n"
            f"{parsed.body_new[:1200] or parsed.body_text[:1200]}"
        )
    else:
        header = (
            f"[bold]From:[/bold] {message.from_addr if message else result.from_addr}\n"
            f"[bold]To:[/bold] {', '.join(message.to) if message else '—'}\n"
            f"[bold]Subject:[/bold] {result.subject or '—'}\n\n"
            f"{result.subject}"
        )
    console.print(Panel(header, title="Email", border_style="cyan"))

    security = analysis.security if analysis is not None else {}
    console.print(
        Panel(
            f"[bold]Category:[/bold] {security.get('category', result.category or '—')}\n"
            f"[bold]Phishing:[/bold] {float(security.get('phishing_score', 0.0)):.2f}  "
            f"[bold]Spam:[/bold] {float(security.get('spam_score', 0.0)):.2f}\n"
            f"[bold]Flags:[/bold] {_flags_text(result.flags)}",
            title="Security",
            border_style="magenta",
        )
    )

    intent = analysis.intent if analysis is not None else ""
    language = analysis.language if analysis is not None else result.language
    console.print(
        Panel(
            f"[bold]Intent:[/bold] {intent or result.intent or '—'}  "
            f"[bold]Confidence:[/bold] {result.confidence:.2f}\n"
            f"[bold]Language:[/bold] {language or '—'}\n"
            f"[bold]Flags:[/bold] {_flags_text(result.flags)}",
            title="Understanding",
            border_style="blue",
        )
    )

    identity = analysis.identity if analysis is not None else {}
    console.print(
        Panel(
            f"[bold]Status:[/bold] {identity.get('status', 'not_requested')}\n"
            f"[bold]Patient:[/bold] {identity.get('patient_id') or '—'}\n"
            f"[bold]Signals:[/bold] {', '.join(identity.get('signals', [])) or '—'}",
            title="Identity",
            border_style="green" if identity.get("status") == "verified" else "yellow",
        )
    )

    tools = [event for event in result.events if event.type == "tool_called"]
    if tools:
        lines = "\n".join(f"• {event.tool} — {event.status} ({event.max_class})" for event in tools)
    else:
        lines = "—"
    console.print(Panel(lines, title="Tools", border_style="white"))

    policy = analysis.policy if analysis is not None else {}
    console.print(
        Panel(
            f"[bold]Outcome:[/bold] {policy.get('outcome', result.outcome or '—')}\n"
            f"[bold]Rule:[/bold] {policy.get('rule_id', '—')}  "
            f"[bold]Risk:[/bold] {policy.get('risk_level', '—')}\n"
            f"[bold]Reasons:[/bold] {', '.join(policy.get('reasons', [])) or '—'}",
            title=f"Policy decision · {result.outcome}",
            border_style="green" if result.outcome == "auto_send" else "yellow",
        )
    )

    if result.draft_id:
        draft = container.drafts.get(result.draft_id)
        if draft is not None:
            actions = "\n".join(f"• {item.human_text}" for item in draft.proposed_actions) or "—"
            console.print(
                Panel(
                    f"[bold]Subject:[/bold] {draft.subject}\n\n{draft.body_text[:1600]}\n\n"
                    f"[bold]Proposed actions:[/bold]\n{actions}",
                    title=f"Draft · {draft.status.value}",
                    border_style="yellow",
                )
            )
    else:
        console.print(Panel("No pending draft.", title="Draft", border_style="yellow"))

    console.print(
        Panel(
            f"[bold]Ticket:[/bold] {result.ticket or '—'}\n"
            f"[bold]SLA due:[/bold] {result.sla_due_at or '—'}\n"
            f"[bold]Interrupted:[/bold] {'yes' if result.interrupted else 'no'}",
            title="Ticket / SLA",
            border_style="cyan",
        )
    )


def render_drafts_table(console: Console, drafts: list[DraftView]) -> None:
    """Print the draft queue sorted by due date/SLA."""
    table = Table(title="Drafts")
    table.add_column("ID", style="dim")
    table.add_column("Status")
    table.add_column("Ticket")
    table.add_column("SLA due")
    table.add_column("Created")
    table.add_column("Flags")
    table.add_column("Subject")
    for draft in drafts:
        table.add_row(
            draft.id[:8],
            draft.status.value,
            draft.ticket_number or "—",
            draft.sla_due_at.strftime("%Y-%m-%d %H:%M") if draft.sla_due_at else "—",
            draft.created_at.strftime("%Y-%m-%d %H:%M"),
            _flags_text([flag.value for flag in draft.flags]),
            draft.subject,
        )
    console.print(table)


def render_draft(console: Console, draft: DraftView) -> None:
    """Print one draft with its policy, actions and body."""
    actions = "\n".join(f"• {item.get('human_text', item)}" for item in draft.proposed_actions)
    console.print(
        Panel(
            f"[bold]ID:[/bold] {draft.id}\n"
            f"[bold]Status:[/bold] {draft.status.value}\n"
            f"[bold]Ticket:[/bold] {draft.ticket_number or '—'}\n"
            f"[bold]SLA due:[/bold] {iso(draft.sla_due_at)}\n"
            f"[bold]Flags:[/bold] {_flags_text([flag.value for flag in draft.flags])}\n"
            f"[bold]Confidence:[/bold] {draft.confidence:.2f}\n"
            f"[bold]Stale:[/bold] {'yes' if draft.stale else 'no'}\n\n"
            f"[bold]Subject:[/bold] {draft.subject}\n\n{draft.body_text}\n\n"
            f"[bold]Proposed actions:[/bold]\n{actions or '—'}",
            title=f"Draft {draft.id[:8]}",
            border_style="yellow",
        )
    )


def render_process_table(console: Console, rows: list[dict[str, Any]]) -> None:
    """Print the batch processing table."""
    table = Table(title="Batch processing")
    for column in ("id", "category", "intent", "outcome", "ticket", "SLA due", "flags"):
        table.add_column(column)
    for row in rows:
        table.add_row(
            str(row.get("id", "")),
            str(row.get("category", "")),
            str(row.get("intent", "")),
            str(row.get("outcome", "")),
            str(row.get("ticket") or "—"),
            str(row.get("sla_due_at") or "—"),
            _flags_text([str(item) for item in row.get("flags", [])]),
        )
    console.print(table)
    counts: dict[str, int] = {}
    for row in rows:
        outcome = str(row.get("outcome", ""))
        counts[outcome] = counts.get(outcome, 0) + 1
    footer = " · ".join(f"{name} {count}" for name, count in sorted(counts.items()))
    console.print(f"[bold]Outcomes:[/bold] {footer}")


def render_audit_table(console: Console, rows: list[Any]) -> None:
    """Print audit rows with a hash preview."""
    table = Table(title="Audit events")
    for column in ("seq", "time", "actor", "event", "subject", "hash"):
        table.add_column(column)
    for row in rows:
        table.add_row(
            str(row.seq),
            row.ts.isoformat(timespec="seconds"),
            row.actor,
            row.event,
            f"{row.subject_type}:{row.subject_id}",
            row.hash[:12],
        )
    console.print(table)


def render_chain(console: Console, status: Any) -> None:
    """Print the hash-chain status."""
    if status.ok:
        console.print(f"[green]chain intact[/green] · {status.events} events")
    else:
        console.print(f"[red]chain broken[/red] at event #{status.broken_at}: {status.detail}")


def iso(value: datetime | None) -> str:
    """Format an optional timestamp."""
    return value.isoformat() if value is not None else "—"


__all__ = [
    "render_audit_table",
    "render_chain",
    "render_draft",
    "render_drafts_table",
    "render_process_table",
    "render_run",
]
