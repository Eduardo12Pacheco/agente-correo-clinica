"""Public package for the Clinica Dental Ceibo email agent."""

import os

# Must be set before LangGraph is imported anywhere in the process.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("agente-correo-clinica")
except PackageNotFoundError:  # pragma: no cover - source checkout without install metadata
    __version__ = "0.1.0.dev0"

__all__ = ["__version__"]
