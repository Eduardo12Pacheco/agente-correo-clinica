"""Structured logging with mandatory redaction (D48)."""

from __future__ import annotations

import logging
import sys
from collections.abc import MutableMapping
from typing import Any, cast

import structlog

from clinic_email_agent.adapters.config import AgentSettings
from clinic_email_agent.adapters.observability.redact import redact_mapping

_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


def redact_processor(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> dict[str, Any]:
    """structlog processor that redacts every string value of the event."""
    return cast(dict[str, Any], redact_mapping(event_dict))


def _level_of(settings: AgentSettings) -> int:
    return getattr(logging, settings.log_level.upper(), logging.INFO)


def configure_logging(settings: AgentSettings, mode: str = "json") -> None:
    """Configure structlog and bridge stdlib/uvicorn records into it."""
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if mode == "json"
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    timestamper = structlog.processors.TimeStamper(fmt="iso", utc=False)
    foreign_timestamper = structlog.processors.TimeStamper(fmt="iso", utc=False)
    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        timestamper,
        redact_processor,
    ]
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    formatter_processors: list[Any] = [
        *shared,
        structlog.stdlib.ProcessorFormatter.remove_processors_meta,
        renderer,
    ]
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=formatter_processors,
        foreign_pre_chain=[
            structlog.processors.add_log_level,
            foreign_timestamper,
            redact_processor,
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(_level_of(settings))
    for name in _UVICORN_LOGGERS:
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(_level_of(settings))


__all__ = ["configure_logging", "redact_processor"]
