"""Entity extraction relative to the injected clock (S25)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.domain.entities import ClinicCatalogue, extract_entities


def make(deps: GraphDeps) -> NodeFn:
    """Build the entity extraction node."""

    catalogue = ClinicCatalogue.from_facts(deps.facts)
    synthetic = bool(deps.settings.synthetic_data)

    def node(state: MailState) -> dict[str, Any]:
        email = parsed(state)
        text = email.body_new or email.body_text
        for attachment in email.attachments:
            if attachment.text:
                text = f"{text}\n{attachment.text}"
        entities = extract_entities(
            text,
            deps.clock.now(),
            catalogue,
            synthetic_allowed=synthetic,
        )
        return {"entities": entities.model_dump(mode="json")}

    return node


__all__ = ["make"]
