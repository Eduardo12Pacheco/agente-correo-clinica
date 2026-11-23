"""Queue a draft, edit it, approve it and show the audit trail.

Run with: ``uv run python examples/02_approval_flow.py``

Only names from ``clinic_email_agent.__all__`` are used. The store is a
throwaway temp directory; run ``clinic-mail seed`` first if you point
``CLINIC_HOME`` at a seeded store to see the proposed booking action.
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
            subject="Quiero agendar una limpieza",
            body=(
                "Hola, quiero agendar una limpieza dental el viernes 4 de diciembre a "
                "las 08:00. Mi cédula es 2811000492 y mi fecha de nacimiento es 05/03/1993."
            ),
        )
    )
    print(f"outcome={result.outcome} ticket={result.ticket} draft={result.draft_id}")
    for draft in agent.list_drafts():
        print(f"draft {draft.id[:8]} status={draft.status.value} subject={draft.subject}")
    if result.draft_id:
        edited = agent.approve_draft(
            result.draft_id,
            "recepcion",
            body_text="Gracias por escribirnos. Recepción revisará su solicitud.",
        )
        print(f"approved draft status={edited.status.value}")
    for row in agent.container.audit.tail(10):
        print(f"audit {row.seq:4d} {row.event}")
finally:
    agent.close()
