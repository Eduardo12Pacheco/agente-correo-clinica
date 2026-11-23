"""Traced node wrapper: span, SSE step and error propagation (S45)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.state import MailState

NodeFn = Callable[[MailState], dict[str, Any]]


def traced(name: str, deps: GraphDeps, fn: NodeFn) -> NodeFn:
    """Wrap ``fn`` with a trace span, a ``pipeline.step`` event and steps list."""

    def node(state: MailState) -> dict[str, Any]:
        run_id = state["run_id"]
        deps.events.publish("pipeline.step", {"run_id": run_id, "node": name, "status": "running"})
        with deps.tracer.span(run_id, name) as span:
            try:
                update = fn(state)
            except Exception as exc:
                if type(exc).__name__ in {"GraphInterrupt", "ParentCommand"}:
                    span.status = "interrupted"
                    raise
                span.status = "error"
                span.detail = {"error": type(exc).__name__}
                deps.events.publish(
                    "pipeline.step",
                    {"run_id": run_id, "node": name, "status": "error"},
                )
                raise
            span.detail = {key: type(value).__name__ for key, value in update.items()}
        deps.events.publish("pipeline.step", {"run_id": run_id, "node": name, "status": "ok"})
        steps = [*state.get("steps", []), name]
        return {**update, "steps": steps}

    node.__name__ = f"node_{name}"
    return node


__all__ = ["NodeFn", "traced"]
