"""Typer command-line interface for ``clinic-mail``."""

import typer

from clinic_email_agent import __version__
from clinic_email_agent.adapters.cli.commands.audit import audit_app
from clinic_email_agent.adapters.cli.commands.chat import chat_command
from clinic_email_agent.adapters.cli.commands.corpus import corpus_app
from clinic_email_agent.adapters.cli.commands.docs import docs_app
from clinic_email_agent.adapters.cli.commands.doctor import doctor_command
from clinic_email_agent.adapters.cli.commands.drafts import drafts_app
from clinic_email_agent.adapters.cli.commands.eval import eval_command
from clinic_email_agent.adapters.cli.commands.graph import graph_command
from clinic_email_agent.adapters.cli.commands.kb import kb_app
from clinic_email_agent.adapters.cli.commands.mail import mail_app
from clinic_email_agent.adapters.cli.commands.privacy import privacy_app
from clinic_email_agent.adapters.cli.commands.process import process_command
from clinic_email_agent.adapters.cli.commands.seed import seed_command
from clinic_email_agent.adapters.cli.commands.serve import serve_command
from clinic_email_agent.adapters.cli.commands.ui import ui_app
from clinic_email_agent.adapters.cli.commands.watch import watch_command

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
app.command("doctor")(doctor_command)
app.command("chat")(chat_command)
app.command("process")(process_command)
app.command("watch")(watch_command)
app.command("serve")(serve_command)
app.command("eval")(eval_command)
app.add_typer(drafts_app, name="drafts")
app.command("graph")(graph_command)
app.add_typer(audit_app, name="audit")
app.add_typer(corpus_app, name="corpus")
app.add_typer(kb_app, name="kb")
app.add_typer(docs_app, name="docs")
app.add_typer(mail_app, name="mail")
app.add_typer(privacy_app, name="privacy")
app.add_typer(ui_app, name="ui")


@app.command()
def version() -> None:
    """Print the installed clinic-mail version."""
    typer.echo(f"clinic-mail {__version__}")
