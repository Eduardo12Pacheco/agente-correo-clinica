"""Process one email with the fake model and print the pipeline outcome.

Run with: ``uv run python examples/01_process_eml.py``

Only names from ``clinic_email_agent.__all__`` are used. The data directory is a
throwaway temp directory, so this example never touches a real clinic store.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from clinic_email_agent import AgentSettings, InboundEmail, create_agent

settings = AgentSettings(
    home=Path(tempfile.mkdtemp()) / "clinic-home",
    llm_provider="fake",
    embed_provider="fake",
)
agent = create_agent(settings)
try:
    result = agent.handle_email(
        InboundEmail(
            from_="Paciente Demo <paciente.demo@correo-ejemplo.example>",
            subject="Precio de limpieza",
            body="Buenos días, ¿cuánto cuesta una limpieza dental?",
        )
    )
    print(f"outcome={result.outcome} ticket={result.ticket} draft={result.draft_id}")
finally:
    agent.close()
