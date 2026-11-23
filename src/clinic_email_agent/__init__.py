"""Public package for the Clinica Dental Ceibo email agent."""

import os

# Must be set before LangGraph is imported anywhere in the process.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from importlib.metadata import PackageNotFoundError, version

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.application.agent import (
    ClinicMailAgent,
    DraftView,
    HandleResult,
    InboundEmail,
    create_agent,
)
from clinic_email_agent.application.events import AgentEvent
from clinic_email_agent.application.ports.embeddings import EmbeddingPort
from clinic_email_agent.application.ports.llm import ChatModelPort
from clinic_email_agent.application.ports.mail import MailboxPort, SenderPort
from clinic_email_agent.domain.clock import Clock, FixedClock
from clinic_email_agent.domain.enums import DraftStatus, Intent, Outcome, RiskFlag

try:
    __version__ = version("agente-correo-clinica")
except PackageNotFoundError:  # pragma: no cover - source checkout without install metadata
    __version__ = "0.1.0.dev0"

__all__ = [  # noqa: RUF022 - order mirrors the published SDK contract S66
    "__version__",
    "ClinicMailAgent",
    "AgentSettings",
    "InboundEmail",
    "HandleResult",
    "DraftView",
    "Outcome",
    "Intent",
    "RiskFlag",
    "DraftStatus",
    "AgentEvent",
    "ChatModelPort",
    "EmbeddingPort",
    "MailboxPort",
    "SenderPort",
    "Clock",
    "FixedClock",
    "create_agent",
]
