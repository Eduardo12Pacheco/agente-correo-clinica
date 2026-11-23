"""Compile the LangGraph pipeline with explicit nodes and conditional edges (S40, D7)."""

from __future__ import annotations

from typing import Any, cast

from langgraph.graph import END, START, StateGraph

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes import (
    agent_draft,
    apply_decision,
    await_approval,
    classify,
    compose_draft,
    decide_policy,
    detect_injection,
    extract_entities,
    ingest,
    parse_mime,
    queue_draft,
    send_ack,
    send_auto,
    terminal,
    thread_message,
    triage,
    verify_identity,
)
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import traced


def build_graph(deps: GraphDeps, *, saver: Any | None = None) -> Any:
    """Build and compile the pipeline; a checkpointer enables interrupt/resume."""
    builder = StateGraph(MailState)
    builder.add_node("ingest", cast(Any, traced("ingest", deps, ingest.make(deps))))
    builder.add_node("parse_mime", cast(Any, traced("parse_mime", deps, parse_mime.make(deps))))
    builder.add_node(
        "thread_message", cast(Any, traced("thread_message", deps, thread_message.make(deps)))
    )
    builder.add_node("triage", cast(Any, traced("triage", deps, triage.make(deps))))
    builder.add_node(
        "detect_injection", cast(Any, traced("detect_injection", deps, detect_injection.make(deps)))
    )
    builder.add_node("classify", cast(Any, traced("classify", deps, classify.make(deps))))
    builder.add_node(
        "extract_entities", cast(Any, traced("extract_entities", deps, extract_entities.make(deps)))
    )
    builder.add_node(
        "verify_identity", cast(Any, traced("verify_identity", deps, verify_identity.make(deps)))
    )
    builder.add_node("agent_draft", cast(Any, traced("agent_draft", deps, agent_draft.make(deps))))
    builder.add_node(
        "compose_draft", cast(Any, traced("compose_draft", deps, compose_draft.make(deps)))
    )
    builder.add_node(
        "decide_policy", cast(Any, traced("decide_policy", deps, decide_policy.make(deps)))
    )
    builder.add_node("send_auto", cast(Any, traced("send_auto", deps, send_auto.make(deps))))
    builder.add_node("queue_draft", cast(Any, traced("queue_draft", deps, queue_draft.make(deps))))
    builder.add_node("send_ack", cast(Any, traced("send_ack", deps, send_ack.make(deps))))
    builder.add_node(
        "await_approval", cast(Any, traced("await_approval", deps, await_approval.make()))
    )
    builder.add_node(
        "apply_decision", cast(Any, traced("apply_decision", deps, apply_decision.make(deps)))
    )
    builder.add_node("suppress", cast(Any, traced("suppress", deps, terminal.make_suppress(deps))))
    builder.add_node(
        "quarantine", cast(Any, traced("quarantine", deps, terminal.make_quarantine(deps)))
    )
    builder.add_node(
        "human_owned", cast(Any, traced("human_owned", deps, terminal.make_human_owned(deps)))
    )
    builder.add_node("finalize", cast(Any, traced("finalize", deps, terminal.make_finalize(deps))))

    builder.add_edge(START, "ingest")
    builder.add_conditional_edges(
        "ingest",
        lambda state: "duplicate" if state.get("duplicate") else "continue",
        {"duplicate": END, "continue": "parse_mime"},
    )
    builder.add_edge("parse_mime", "thread_message")
    builder.add_edge("thread_message", "triage")
    builder.add_conditional_edges(
        "triage",
        triage.route,
        {
            "suppress": "suppress",
            "quarantine": "quarantine",
            "human_owned": "human_owned",
            "continue": "detect_injection",
            "duplicate": END,
        },
    )
    builder.add_edge("detect_injection", "classify")
    builder.add_edge("classify", "extract_entities")
    builder.add_edge("extract_entities", "verify_identity")
    builder.add_edge("verify_identity", "agent_draft")
    builder.add_edge("agent_draft", "compose_draft")
    builder.add_edge("compose_draft", "decide_policy")
    builder.add_conditional_edges(
        "decide_policy",
        decide_policy.route,
        {"send_auto": "send_auto", "queue_draft": "queue_draft"},
    )
    builder.add_edge("send_auto", "finalize")
    builder.add_edge("queue_draft", "send_ack")
    builder.add_edge("send_ack", "await_approval")
    builder.add_edge("await_approval", "apply_decision")
    builder.add_edge("apply_decision", "finalize")
    builder.add_edge("suppress", "finalize")
    builder.add_edge("quarantine", "finalize")
    builder.add_edge("human_owned", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=saver)


__all__ = ["build_graph"]
