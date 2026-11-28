import type { Analysis, ThreadEvent } from "@/api/types";

export type StageId =
  | "received"
  | "security"
  | "intent"
  | "identity"
  | "tools"
  | "policy"
  | "send";

export type StageState = "ok" | "flagged" | "blocked" | "awaiting" | "skipped";

export type SendKind = "auto" | "approval" | "blocked" | "none";

export interface PipelineStage {
  id: StageId;
  state: StageState;
  events: ThreadEvent[];
  flags?: string[];
  intent?: string;
  confidence?: number;
  identity?: string;
  tools?: string[];
  blockedTools?: string[];
  ruleId?: string;
  outcome?: string;
  reasons?: string[];
  sendKind?: SendKind;
  parseWarnings?: number;
}

const SECURITY_BLOCKING_FLAGS = new Set([
  "phishing",
  "spam",
  "phishing_suspect",
  "spoofed_internal_sender",
  "auth_fail",
]);

function eventsOf(events: ThreadEvent[], ...names: string[]): ThreadEvent[] {
  const wanted = new Set(names);
  return events.filter((event) => wanted.has(event.event));
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String) : [];
}

function numberValue(value: unknown): number | undefined {
  return typeof value === "number" ? value : undefined;
}

/**
 * Keep only the events of the newest agent run.
 *
 * A thread can receive several emails; the badge row must describe the run
 * that produced the current reply, not every historical run.
 */
export function latestRunEvents(events: ThreadEvent[]): ThreadEvent[] {
  const agentActors = events
    .map((event) => event.actor)
    .filter((actor) => actor.startsWith("agent:"));
  if (agentActors.length === 0) {
    return events;
  }
  const lastActor = agentActors[agentActors.length - 1];
  const distinct = new Set(agentActors);
  if (distinct.size <= 1) {
    return events;
  }
  const firstOfLast = events.findIndex((event) => event.actor === lastActor);
  return firstOfLast >= 0 ? events.slice(firstOfLast) : events;
}

function latest(events: ThreadEvent[], ...names: string[]): ThreadEvent | undefined {
  return eventsOf(events, ...names).at(-1);
}

function receivedStage(events: ThreadEvent[]): PipelineStage {
  const related = eventsOf(events, "mail.received", "mail.parsed", "mail.threaded");
  const parsed = latest(events, "mail.parsed");
  const warnings = numberValue(parsed?.payload.warnings) ?? 0;
  if (related.length === 0) {
    return { id: "received", state: "skipped", events: [] };
  }
  return {
    id: "received",
    state: warnings > 0 ? "flagged" : "ok",
    events: related,
    parseWarnings: warnings,
  };
}

function securityStage(events: ThreadEvent[], analysis: Analysis | null): PipelineStage {
  const related = eventsOf(
    events,
    "security.flagged",
    "guardrail.injection",
    "mail.quarantined",
    "mail.suppressed",
  );
  const security = latest(events, "security.flagged");
  const flags = new Set<string>(strings(security?.payload.flags));
  for (const flag of analysis?.risk_flags ?? []) {
    flags.add(flag);
  }
  const allFlags = [...flags];
  if (related.length === 0) {
    return { id: "security", state: "skipped", events: [], flags: allFlags };
  }
  const quarantined = Boolean(latest(events, "mail.quarantined"));
  if (quarantined || allFlags.some((flag) => SECURITY_BLOCKING_FLAGS.has(flag))) {
    return { id: "security", state: "blocked", events: related, flags: allFlags };
  }
  return {
    id: "security",
    state: allFlags.length > 0 ? "flagged" : "ok",
    events: related,
    flags: allFlags,
  };
}

function intentStage(events: ThreadEvent[]): PipelineStage {
  const event = latest(events, "intent.classified");
  if (!event) {
    return { id: "intent", state: "skipped", events: [] };
  }
  const confidence = numberValue(event.payload.confidence);
  return {
    id: "intent",
    state: confidence !== undefined && confidence < 0.6 ? "flagged" : "ok",
    events: eventsOf(events, "intent.classified", "extract_entities"),
    intent: typeof event.payload.intent === "string" ? event.payload.intent : undefined,
    confidence,
  };
}

function identityStage(events: ThreadEvent[]): PipelineStage {
  const related = eventsOf(
    events,
    "identity.checked",
    "identity.verified",
    "identity.failed",
    "identity.locked",
  );
  if (related.length === 0) {
    return { id: "identity", state: "skipped", events: [] };
  }
  const locked = Boolean(latest(events, "identity.locked"));
  const failed = Boolean(latest(events, "identity.failed"));
  const verified = Boolean(latest(events, "identity.verified"));
  const last = related[related.length - 1];
  const identity = last ? last.event.replace("identity.", "") : "checked";
  if (locked) {
    return { id: "identity", state: "blocked", events: related, identity: "locked" };
  }
  return {
    id: "identity",
    state: failed ? "flagged" : verified ? "ok" : "flagged",
    events: related,
    identity,
  };
}

function toolsStage(events: ThreadEvent[]): PipelineStage {
  const related = eventsOf(events, "tool.called", "tool.blocked");
  if (related.length === 0) {
    return { id: "tools", state: "skipped", events: [] };
  }
  const tools: string[] = [];
  const blockedTools: string[] = [];
  for (const event of related) {
    const tool = typeof event.payload.tool === "string" ? event.payload.tool : "tool";
    if (event.event === "tool.blocked") {
      blockedTools.push(tool);
    } else {
      tools.push(tool);
    }
  }
  return {
    id: "tools",
    state: blockedTools.length > 0 ? "blocked" : "ok",
    events: related,
    tools,
    blockedTools,
  };
}

function policyStage(events: ThreadEvent[], analysis: Analysis | null): PipelineStage {
  const event = latest(events, "policy.decision", "policy.decided");
  const policy = (analysis?.policy ?? {}) as Record<string, unknown>;
  const since = (key: string) => (typeof policy[key] === "string" ? String(policy[key]) : undefined);
  const ruleId =
    (typeof event?.payload.rule_id === "string" ? event.payload.rule_id : undefined) ??
    since("rule_id");
  const outcome =
    (typeof event?.payload.outcome === "string" ? event.payload.outcome : undefined) ??
    since("outcome");
  const reasons = strings(event?.payload.reasons).length
    ? strings(event?.payload.reasons)
    : strings(policy.reasons);
  if (!event && !outcome) {
    return { id: "policy", state: "skipped", events: [] };
  }
  let state: StageState = "flagged";
  if (outcome === "auto_send") {
    state = "ok";
  } else if (outcome === "suppress" || outcome === "quarantine") {
    state = "blocked";
  }
  return {
    id: "policy",
    state,
    events: eventsOf(events, "policy.decision", "policy.decided"),
    ruleId,
    outcome,
    reasons,
  };
}

function sendStage(events: ThreadEvent[], policy: PipelineStage): PipelineStage {
  const related = eventsOf(
    events,
    "draft.created",
    "draft.approved",
    "draft.rejected",
    "mail.ack_sent",
    "mail.ack_skipped",
    "mail.auto_sent",
    "mail.sent",
    "mail.suppressed",
    "mail.quarantined",
    "policy.blocked_output",
  );
  const blocked = Boolean(
    latest(events, "policy.blocked_output") ||
      latest(events, "draft.rejected") ||
      latest(events, "mail.suppressed") ||
      latest(events, "mail.quarantined") ||
      policy.outcome === "suppress" ||
      policy.outcome === "quarantine",
  );
  const approved = Boolean(
    latest(events, "mail.auto_sent") ||
      latest(events, "mail.sent") ||
      latest(events, "draft.approved"),
  );
  const acked = Boolean(latest(events, "mail.ack_sent"));
  const awaiting = Boolean(latest(events, "draft.created")) && !approved && !blocked;
  let sendKind: SendKind = "none";
  let state: StageState = "skipped";
  if (blocked) {
    sendKind = "blocked";
    state = "blocked";
  } else if (awaiting) {
    sendKind = "approval";
    state = "awaiting";
  } else if (approved || acked) {
    sendKind = "auto";
    state = "ok";
  } else if (policy.state === "flagged") {
    sendKind = "approval";
    state = "awaiting";
  }
  return { id: "send", state, events: related, sendKind };
}

/** Build the seven pipeline stages shown at the top of a thread. */
export function buildPipeline(
  events: ThreadEvent[],
  analysis: Analysis | null,
): PipelineStage[] {
  const scoped = latestRunEvents(events);
  const policy = policyStage(scoped, analysis);
  return [
    receivedStage(scoped),
    securityStage(scoped, analysis),
    intentStage(scoped),
    identityStage(scoped),
    toolsStage(scoped),
    policy,
    sendStage(scoped, policy),
  ];
}
