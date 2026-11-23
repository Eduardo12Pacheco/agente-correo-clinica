"""``clinic-mail mail``: account management and test sends (S4, S49)."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from clinic_email_agent.adapters.cli.commands._shared import build_agent
from clinic_email_agent.adapters.mail.factory import create_mailbox, create_sender
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.application.ports.repositories import AccountRecord
from clinic_email_agent.domain.errors import AuthFailed, ChannelDisabled, DomainError

mail_app = typer.Typer(help="Manage mail accounts and send a test message.")
accounts_app = typer.Typer(help="List, add, test and remove mail accounts.")
mail_app.add_typer(accounts_app, name="accounts")
console = Console(width=200)

_CLINIC_ADDRESS = "citas@ceibo-dental.example"
_CLINIC_NAME = "Recepción — Clínica Dental Ceibo"


def _agent() -> object:
    return build_agent("fake")


def _account_row(account: AccountRecord) -> dict[str, str]:
    return {
        "id": account.id,
        "name": account.name,
        "kind": account.kind,
        "host": account.imap_host or "local simulator",
        "username": account.username or "—",
        "enabled": "yes" if account.enabled else "no",
    }


@accounts_app.command("list")
def accounts_list() -> None:
    """List the configured mail accounts (never prints credentials)."""
    agent = _agent()
    try:
        container = agent.container  # type: ignore[attr-defined]
        accounts = container.accounts.list()
        table = Table(title="Mail accounts")
        for column in ("id", "name", "kind", "host", "username", "enabled"):
            table.add_column(column)
        for account in accounts:
            row = _account_row(account)
            table.add_row(*(row[key] for key in row))
        console.print(table)
    finally:
        agent.close()  # type: ignore[attr-defined]


@accounts_app.command("add")
def accounts_add(  # noqa: PLR0913, PLR0917 - Typer options are the CLI contract
    account_id: str = typer.Option(..., "--id", help="Stable account id, e.g. imap-local."),
    name: str = typer.Option("", "--name", help="Human-readable account name."),
    kind: str = typer.Option("simulator", "--kind", help="simulator or imap."),
    host: str | None = typer.Option(None, "--host", help="IMAP/SMTP host."),
    imap_port: int | None = typer.Option(None, "--imap-port", min=1, max=65535),
    smtp_port: int | None = typer.Option(None, "--smtp-port", min=1, max=65535),
    security: str = typer.Option("ssl", "--security", help="ssl, starttls or none."),
    user: str | None = typer.Option(None, "--user", help="IMAP/SMTP username."),
    auth_mode: str = typer.Option("password", "--auth-mode", help="password or xoauth2."),
    no_verify_certs: bool = typer.Option(
        False, "--no-verify-certs", help="Disable certificate verification (loopback only)."
    ),
) -> None:
    """Create or update an account configuration without storing secrets."""
    if kind not in {"simulator", "imap"}:
        typer.echo("--kind must be simulator or imap", err=True)
        raise typer.Exit(code=2)
    if security not in {"ssl", "starttls", "none"}:
        typer.echo("--security must be ssl, starttls or none", err=True)
        raise typer.Exit(code=2)
    if auth_mode not in {"password", "xoauth2"}:
        typer.echo("--auth-mode must be password or xoauth2", err=True)
        raise typer.Exit(code=2)
    agent = _agent()
    try:
        container = agent.container  # type: ignore[attr-defined]
        container.accounts.upsert(
            AccountRecord(
                id=account_id,
                name=name or account_id,
                kind=kind,
                imap_host=host,
                imap_port=imap_port if kind == "imap" else None,
                imap_security=security if kind == "imap" else None,
                smtp_host=host,
                smtp_port=smtp_port if kind == "imap" else None,
                smtp_security=security if kind == "imap" else None,
                username=user,
                auth_mode=auth_mode,
                verify_certs=not no_verify_certs,
                auto_send_enabled=False,
            )
        )
        console.print(f"Account [bold]{account_id}[/bold] saved.")
    finally:
        agent.close()  # type: ignore[attr-defined]


@accounts_app.command("remove")
def accounts_remove(
    account_id: str = typer.Argument(..., help="Account id to delete."),
) -> None:
    """Delete an account configuration (the audit trail is kept)."""
    agent = _agent()
    try:
        container = agent.container  # type: ignore[attr-defined]
        if not container.accounts.delete(account_id):
            typer.echo(f"unknown account: {account_id}", err=True)
            raise typer.Exit(code=1)
        console.print(f"Account [bold]{account_id}[/bold] removed.")
    finally:
        agent.close()  # type: ignore[attr-defined]


@accounts_app.command("test")
def accounts_test(
    account_id: str = typer.Argument(..., help="Account id to test."),
) -> None:
    """Connect to an account and print its capabilities (never secrets)."""
    agent = _agent()
    mailbox = None
    try:
        container = agent.container  # type: ignore[attr-defined]
        account = container.accounts.get(account_id)
        if account is None:
            typer.echo(f"unknown account: {account_id}", err=True)
            raise typer.Exit(code=1)
        mailbox = create_mailbox(
            account,
            container.settings,
            clock=container.clock,
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
        )
        mailbox.connect()
        capabilities = mailbox.capabilities()
        sender = create_sender(
            account,
            container.settings,
            clock=container.clock,
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
        )
        health = sender.health()
        table = Table(title=f"Account {account_id}")
        table.add_column("check")
        table.add_column("value")
        table.add_row("mode", mailbox.status().mode)
        table.add_row("idle", str(capabilities.idle))
        table.add_row("move", str(capabilities.move))
        table.add_row("uidplus", str(capabilities.uidplus))
        table.add_row("sender", f"{health.ok} ({health.provider})")
        console.print(table)
    except (AuthFailed, ChannelDisabled, DomainError) as error:
        console.print(f"[red]Connection failed:[/red] {error}")
        raise typer.Exit(code=3) from error
    finally:
        if mailbox is not None:
            mailbox.close()
        agent.close()  # type: ignore[attr-defined]


@mail_app.command("send-test")
def send_test(
    to: str = typer.Option(..., "--to", help="Recipient address."),
    account: str = typer.Option("sim", "--account", help="Mail account id."),
) -> None:
    """Send a plain test message through the account sender."""
    agent = _agent()
    try:
        container = agent.container  # type: ignore[attr-defined]
        account_record = container.accounts.get(account)
        if account_record is None:
            typer.echo(f"unknown account: {account}", err=True)
            raise typer.Exit(code=1)
        sender = create_sender(
            account_record,
            container.settings,
            clock=container.clock,
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
        )
        receipt = sender.send(
            OutgoingMessage(
                from_addr=_CLINIC_ADDRESS,
                from_name=_CLINIC_NAME,
                to=[to],
                subject=(f"Prueba de correo — {container.clock.now().strftime('%Y-%m-%d %H:%M')}"),
                body_text="Este es un mensaje de prueba de Clínica Dental Ceibo.",
            )
        )
        console.print(f"Sent [bold]{receipt.message_id}[/bold] to {to}.")
    except DomainError as error:
        console.print(f"[red]Send failed:[/red] {error}")
        raise typer.Exit(code=1) from error
    finally:
        agent.close()  # type: ignore[attr-defined]


__all__ = ["mail_app"]
