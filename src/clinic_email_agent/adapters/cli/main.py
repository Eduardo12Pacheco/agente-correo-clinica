"""Typer command-line interface for ``clinic-mail``."""

import typer

from clinic_email_agent import __version__
from clinic_email_agent.adapters.cli.commands.corpus import corpus_app
from clinic_email_agent.adapters.cli.commands.seed import seed_command

app = typer.Typer(
    name="clinic-mail",
    help="Clinica Dental Ceibo email agent: process, review and send mail safely.",
    no_args_is_help=True,
    add_completion=False,
)


@app.callback()
def _root() -> None:
    """Clinica Dental Ceibo email agent."""


app.command("seed")(seed_command)
app.add_typer(corpus_app, name="corpus")


@app.command()
def version() -> None:
    """Print the installed clinic-mail version."""
    typer.echo(f"clinic-mail {__version__}")
