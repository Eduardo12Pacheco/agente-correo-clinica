"""Apply the operator decision: execute actions, send, audit (D33, S38)."""

from __future__ import annotations

from typing import Any

from clinic_email_agent.application.graph.deps import GraphDeps
from clinic_email_agent.application.graph.nodes._common import parsed
from clinic_email_agent.application.graph.state import MailState
from clinic_email_agent.application.graph.traced import NodeFn
from clinic_email_agent.application.ports.mail import OutgoingMessage
from clinic_email_agent.application.tools.models import ToolContext
from clinic_email_agent.domain.enums import DraftStatus, ThreadStatus
from clinic_email_agent.domain.errors import PolicyViolation
from clinic_email_agent.domain.models import IdentityState, ProposedAction


def _final_content(deps: GraphDeps, draft_id: str) -> tuple[str, str]:
    revisions = deps.drafts.revisions(draft_id)
    if revisions:
        latest = revisions[-1]
        return latest.subject, latest.body_text
    draft = deps.drafts.get(draft_id)
    if draft is None:  # pragma: no cover - defensive
        raise KeyError(draft_id)
    return draft.subject, draft.body_text


def make(deps: GraphDeps) -> NodeFn:
    """Build the decision application node."""

    def node(state: MailState) -> dict[str, Any]:
        draft_id = state.get("draft_id")
        if not draft_id:
            return {"outcome": {"status": "failed", "reason": "missing_draft"}}
        draft = deps.drafts.get(draft_id)
        if draft is None:
            return {"outcome": {"status": "failed", "reason": "draft_not_found"}}
        approval = state.get("approval") or {}
        action = str(approval.get("action", "reject"))
        operator = str(approval.get("operator", "operator"))
        now = deps.clock.now()
        if action != "approve":
            deps.drafts.set_status(
                draft_id, DraftStatus.REJECTED, decided_by=operator, decided_at=now
            )
            if bool(approval.get("handoff", False)):
                deps.threads.set_status(draft.thread_id, ThreadStatus.HUMAN)
            deps.audit.append(
                "operator",
                "draft.rejected",
                "draft",
                draft_id,
                {"reason": str(approval.get("reason", "")), "operator": operator},
                ts=now,
            )
            deps.events.publish(
                "draft.rejected",
                {
                    "draft_id": draft_id,
                    "operator": operator,
                    "reason": str(approval.get("reason", "")),
                },
            )
            return {"outcome": {"status": "rejected"}}

        subject, body = _final_content(deps, draft_id)
        identity = IdentityState.model_validate(state.get("identity", {}))
        ctx = ToolContext(
            run_id=state["run_id"],
            identity=identity,
            clock=deps.clock,
            account_id=state.get("account_id", "sim"),
            recipient_email=parsed(state).from_.addr,
            tool_call_limit=int(state.get("settings", {}).get("tool_call_limit", 6)),
            settings=dict(state.get("settings", {})),
        )
        processed = tuple(str(item.get("idempotency_key", "")) for item in draft.action_results)
        results = list(draft.action_results)
        for record in draft.proposed_actions:
            proposed = ProposedAction(
                kind=record.kind,
                args=dict(record.args),
                human_text=record.human_text,
                risk=record.risk,
                idempotency_key=record.idempotency_key,
            )
            result = deps.gate.execute_proposed_action(proposed, ctx, processed=processed)
            results.append(
                {
                    "idempotency_key": proposed.idempotency_key,
                    "status": result.status,
                    "reason": result.reason,
                    "detail": result.detail,
                }
            )
            deps.drafts.set_action_results(draft_id, results)
            processed = (*processed, proposed.idempotency_key)
            if result.status != "ok":
                deps.drafts.set_status(
                    draft_id, DraftStatus.FAILED, decided_by=operator, decided_at=now
                )
                deps.audit.append(
                    "operator",
                    "action.failed",
                    "draft",
                    draft_id,
                    {"kind": proposed.kind.value, "reason": result.reason or ""},
                    ts=now,
                )
                return {"outcome": {"status": "failed", "reason": result.reason or "action"}}

        email = parsed(state)
        ticket = state.get("ticket", {})
        references = [*email.references, email.message_id] if email.message_id else []
        message = OutgoingMessage(
            from_addr=deps.settings.clinic_from,
            from_name=deps.settings.clinic_from_name,
            to=[email.from_.addr],
            subject=subject,
            body_text=body,
            in_reply_to=email.message_id,
            references=[item for item in references if item],
            kind="reply",
            ticket=str(ticket.get("number", "")),
        )
        try:
            receipt = deps.sender.send(message)
        except PolicyViolation as exc:
            deps.drafts.set_status(
                draft_id, DraftStatus.FAILED, decided_by=operator, decided_at=now
            )
            deps.audit.append(
                "operator",
                "policy.blocked_output",
                "draft",
                draft_id,
                {"codes": exc.violations},
                ts=now,
            )
            return {"outcome": {"status": "failed", "reason": "output_blocked"}}
        deps.drafts.set_status(draft_id, DraftStatus.SENT, decided_by=operator, decided_at=now)
        deps.messages.mark_status(state["message_id"], "processed")
        deps.messages.move(state["message_id"], "Procesados")
        if ticket.get("id"):
            deps.tickets.mark_first_response(str(ticket["id"]), now)
        if state.get("thread", {}).get("status") != "locked":
            deps.threads.set_status(draft.thread_id, ThreadStatus.BOT)
        deps.audit.append(
            "operator",
            "draft.approved",
            "draft",
            draft_id,
            {"operator": operator, "actions": len(results)},
            ts=now,
        )
        deps.audit.append(
            "operator",
            "mail.sent",
            "draft",
            draft_id,
            {"sent_message_id": receipt.message_id, "ticket": ticket.get("number", "")},
            ts=now,
        )
        deps.events.publish("draft.approved", {"draft_id": draft_id, "operator": operator})
        deps.events.publish(
            "draft.sent", {"draft_id": draft_id, "sent_message_id": receipt.message_id}
        )
        return {"outcome": {"status": "sent", "sent_message_id": receipt.message_id}}

    return node


__all__ = ["make"]
