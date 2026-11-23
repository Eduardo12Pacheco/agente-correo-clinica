"""``clinic-mail drafts``: operator approval queue from the terminal (S35, T14)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from clinic_email_agent.adapters.cli.commands._shared import build_agent
from clinic_email_agent.adapters.cli.render import render_draft, render_drafts_table
from clinic_email_agent.domain.enums import DraftStatus
from clinic_email_agent.domain.errors import DomainError

drafts_app = typer.Typer(help="List, show, approve or reject queued drafts.")


def _status(value: str | None) -> DraftStatus | None:
    if value is None:
        return None
    try:
        return DraftStatus(value)
    except ValueError as error:
        raise typer.BadParameter(
            "status must be pending, sent, rejected, failed or superseded"
        ) from error


@drafts_app.command("list")
def list_command(
    status: str | None = typer.Option(None, "--status", help="Filter by draft status."),
) -> None:
    """List queued drafts, newest first."""
    agent = build_agent()
    try:
        render_drafts_table(Console(), agent.list_drafts(_status(status)))
    finally:
        agent.close()


@drafts_app.command("show")
def show_command(draft_id: str = typer.Argument(..., help="Draft id.")) -> None:
    """Show one draft with its body, flags and proposed actions."""
    agent = build_agent()
    try:
        render_draft(Console(), agent.get_draft(draft_id))
    except KeyError as error:
        typer.echo(f"draft not found: {draft_id}", err=True)
        raise typer.Exit(code=1) from error
    finally:
        agent.close()


@drafts_app.command("approve")
def approve_command(
    draft_id: str = typer.Argument(..., help="Draft id."),
    edit_file: Path | None = typer.Option(  # noqa: B008 - Typer option in a default
        None,
        "--edit-file",
        exists=True,
        dir_okay=False,
        readable=True,
        help="Replace the body with this text file before approving.",
    ),
    operator: str = typer.Option("recepcion", "--operator", help="Operator username."),
) -> None:
    """Approve a pending draft (optionally after editing) and send it."""
    agent = build_agent()
    try:
        body = edit_file.read_text(encoding="utf-8") if edit_file is not None else None
        draft = agent.approve_draft(draft_id, operator, body_text=body)
        typer.echo(f"draft {draft.id} {draft.status.value}")
    except KeyError as error:
        typer.echo(f"draft not found: {draft_id}", err=True)
        raise typer.Exit(code=1) from error
    except DomainError as error:
        typer.echo(f"cannot approve draft: {error}", err=True)
        raise typer.Exit(code=1) from error
    finally:
        agent.close()


@drafts_app.command("reject")
def reject_command(
    draft_id: str = typer.Argument(..., help="Draft id."),
    reason: str = typer.Option(..., "--reason", help="Mandatory rejection reason."),
    handoff: bool = typer.Option(False, "--handoff", help="Hand the thread to a human."),
    operator: str = typer.Option("recepcion", "--operator", help="Operator username."),
) -> None:
    """Reject a pending draft with a reason."""
    agent = build_agent()
    try:
        draft = agent.reject_draft(draft_id, operator, reason, handoff=handoff)
        typer.echo(f"draft {draft.id} {draft.status.value}")
    except KeyError as error:
        typer.echo(f"draft not found: {draft_id}", err=True)
        raise typer.Exit(code=1) from error
    except DomainError as error:
        typer.echo(f"cannot reject draft: {error}", err=True)
        raise typer.Exit(code=1) from error
    finally:
        agent.close()


__all__ = ["drafts_app"]
