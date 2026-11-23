"""``clinic-mail watch``: continuous IDLE/polling ingestion (S7)."""

from __future__ import annotations

import signal
import threading
from types import FrameType

import typer
from rich.console import Console

from clinic_email_agent.adapters.cli.commands._shared import build_agent
from clinic_email_agent.adapters.mail.factory import create_mailbox
from clinic_email_agent.adapters.mail.polling import Watcher
from clinic_email_agent.application.services.ingestion import (
    IngestionService,
    IngestionSettings,
)
from clinic_email_agent.domain.errors import ChannelDisabled


def watch_command(
    account: str = typer.Option("sim", "--account", help="Mail account id."),
    poll_interval: int | None = typer.Option(
        None, "--poll-interval", min=1, help="Seconds between polls without IDLE."
    ),
    model: str | None = typer.Option(
        None, "--model", help="LLM provider: fake, ollama or openai (default from settings)."
    ),
) -> None:
    """Watch a mailbox continuously and process new mail until SIGINT/SIGTERM."""
    console = Console()
    agent = build_agent(model)
    container = agent.container
    stop = threading.Event()

    def _stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    previous = {sig: signal.signal(sig, _stop) for sig in (signal.SIGINT, signal.SIGTERM)}
    mailbox = None
    try:
        account_record = container.accounts.get(account)
        if account_record is None:
            console.print(f"[red]Unknown mail account:[/red] {account}")
            raise typer.Exit(code=1)
        mailbox = create_mailbox(
            account_record,
            container.settings,
            clock=container.clock,
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
        )
        mailbox.connect()
        ingestion = IngestionService(
            messages=container.messages,
            accounts=container.accounts,
            raw_store=container.raw,
            clock=container.clock,
        )
        watcher = Watcher(
            mailbox=mailbox,
            ingestion=ingestion,
            account_id=account_record.id,
            runner=container.runner,
            settings=IngestionSettings(
                max_message_bytes=container.settings.max_message_bytes,
                limit=100,
            ),
            poll_interval_s=poll_interval or container.settings.poll_interval_s,
            idle_reissue_s=container.settings.idle_reissue_s,
            backoff_max_s=container.settings.poll_backoff_max_s,
        )
        console.print(
            f"Watching [bold]{account_record.name}[/bold] ({account_record.kind}) — Ctrl+C to stop."
        )
        watcher.run(stop)
        report = watcher.last_report
        console.print(
            f"Stopped: fetched {report.fetched}, processed {report.processed}, "
            f"skipped {report.skipped}, failed {report.failed}."
        )
        if watcher.status == "auth_failed":
            raise typer.Exit(code=1)
    except ChannelDisabled as error:
        console.print(f"[red]Mail channel disabled:[/red] {error}")
        raise typer.Exit(code=3) from error
    finally:
        if mailbox is not None:
            mailbox.close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        agent.close()


__all__ = ["watch_command"]
