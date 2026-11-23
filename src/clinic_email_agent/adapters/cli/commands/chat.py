"""``clinic-mail chat`` command (S50, T14)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from clinic_email_agent.adapters.cli.chat import run_interactive, run_script
from clinic_email_agent.adapters.cli.commands._shared import build_agent


def chat_command(
    model: str | None = typer.Option(
        None, "--model", help="LLM provider: fake, ollama or openai (default from settings)."
    ),
    script: Path | None = typer.Option(  # noqa: B008 - Typer option in a default
        None,
        "--script",
        exists=True,
        dir_okay=False,
        readable=True,
        help="Run a scripted session instead of reading stdin.",
    ),
    account: str = typer.Option("sim", "--account", help="Mail account id."),
) -> None:
    """Chat with the email agent in the terminal, showing every pipeline panel."""
    del account  # the simulator account is the only one in T14
    console = Console()
    agent = build_agent(model)
    try:
        if script is not None:
            code = run_script(agent, console, script.read_text(encoding="utf-8"))
        else:
            code = run_interactive(agent, console)
    finally:
        agent.close()
    if code:
        raise typer.Exit(code=code)


__all__ = ["chat_command"]
