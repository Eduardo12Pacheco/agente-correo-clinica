"""Plug custom ports into the agent: a printing sender and a directory mailbox.

Run with: ``uv run python examples/03_custom_ports.py``

Only names from ``clinic_email_agent.__all__`` are used. The mailbox and sender
implement the public ``MailboxPort``/``SenderPort`` shapes by duck typing, which
is exactly how a new channel adapter is added.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace

from clinic_email_agent import AgentSettings, InboundEmail, create_agent


class PrintingSender:
    """A ``SenderPort`` that prints the outgoing message instead of sending it."""

    def __init__(self) -> None:
        self.sent: list[object] = []

    def send(self, message: object) -> SimpleNamespace:
        self.sent.append(message)
        print(f"would send: {getattr(message, 'subject', '')}")
        return SimpleNamespace(
            message_id="<demo@ceibo-dental.example>", sent_at=None, raw_sha256=""
        )

    def health(self) -> SimpleNamespace:
        return SimpleNamespace(ok=True, detail="printing sender", provider="demo")


class DirectoryMailbox:
    """A ``MailboxPort``-shaped reader over a directory of ``.eml`` files."""

    account_id = "demo"

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def connect(self) -> None:
        return None

    def close(self) -> None:
        return None

    def fetch_new(self, folder: str = "INBOX", **_: object) -> list[SimpleNamespace]:
        del folder
        return [
            SimpleNamespace(raw=path.read_bytes(), uid=index)
            for index, path in enumerate(sorted(self._directory.glob("*.eml")), start=1)
        ]


work = Path(tempfile.mkdtemp())
inbox = work / "inbox"
inbox.mkdir()
(inbox / "demo.eml").write_bytes(
    InboundEmail(
        from_="Paciente Demo <paciente.demo@correo-ejemplo.example>",
        subject="Horario del sábado",
        body="¿Cuál es el horario de atención los sábados?",
    ).to_bytes()
)

settings = AgentSettings(home=work / "clinic-home", llm_provider="fake", embed_provider="fake")
sender = PrintingSender()
agent = create_agent(settings, sender=sender, mailbox=DirectoryMailbox(inbox))
try:
    mailbox = DirectoryMailbox(inbox)
    for message in mailbox.fetch_new():
        result = agent.handle_email(message.raw)
        print(f"outcome={result.outcome}")
    print(f"messages printed by the custom sender: {len(sender.sent)}")
finally:
    agent.close()
