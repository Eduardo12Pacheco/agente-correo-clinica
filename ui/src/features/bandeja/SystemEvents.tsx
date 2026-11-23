import { Activity } from "lucide-react";

import type { ThreadEvent } from "@/api/types";
import { useT } from "@/i18n/useT";
import { formatClock } from "@/features/bandeja/format";

const EVENT_KEYS = {
  "mail.received": "mailReceived",
  "mail.parsed": "mailParsed",
  "mail.threaded": "mailThreaded",
  "security.flagged": "securityFlagged",
  "intent.classified": "intentClassified",
  "identity.verified": "identityVerified",
  "identity.failed": "identityFailed",
  "identity.locked": "identityLocked",
  "tool.called": "toolCalled",
  "tool.blocked": "toolBlocked",
  "policy.decision": "policyDecision",
  "draft.created": "draftCreated",
  "mail.ack_sent": "mailAckSent",
  "mail.sent": "mailSent",
  "mail.auto_sent": "mailAutoSent",
  "draft.approved": "draftApproved",
  "draft.rejected": "draftRejected",
  "action.executed": "actionExecuted",
} as const;

type EventKey = (typeof EVENT_KEYS)[keyof typeof EVENT_KEYS];

export function eventLabel(event: ThreadEvent): { key: EventKey | "other"; tool?: string } {
  const key = EVENT_KEYS[event.event as keyof typeof EVENT_KEYS];
  const tool = typeof event.payload.tool === "string" ? event.payload.tool : undefined;
  return key ? { key, tool } : { key: "other", tool };
}

export function SystemEvent({ event }: { event: ThreadEvent }) {
  const t = useT();
  const { key, tool } = eventLabel(event);
  const label = t(`events.${key}`);
  return (
    <details className="group flex flex-col items-center px-4 py-1">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 text-caption text-text-muted focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]">
        <Activity size={12} strokeWidth={1.5} aria-hidden />
        <span>{tool ? `${label}: ${tool}` : label}</span>
        <span className="text-text-subtle">{formatClock(event.ts)}</span>
      </summary>
      <pre className="mt-2 max-h-48 w-full overflow-auto rounded-[6px] border border-border bg-surface-2 p-2 font-mono text-[12px] leading-5 text-text scrollbar-thin">
        {JSON.stringify({ event: event.event, actor: event.actor, payload: event.payload }, null, 2)}
      </pre>
    </details>
  );
}

export function SystemEvents({ events }: { events: ThreadEvent[] }) {
  if (events.length === 0) {
    return null;
  }
  return (
    <div className="flex flex-col gap-1">
      {events.map((event) => (
        <SystemEvent key={event.seq} event={event} />
      ))}
    </div>
  );
}
