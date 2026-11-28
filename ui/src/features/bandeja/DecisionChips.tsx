import { Link } from "react-router-dom";

import type { Analysis, ThreadEvent } from "@/api/types";
import { Badge } from "@/components/Badge";
import type { BadgeVariant } from "@/components/Badge";
import { useT } from "@/i18n/useT";
import { formatPercent } from "@/lib/format";
import {
  identityLabel,
  outcomeLabel,
  toolLabel,
} from "@/features/bandeja/labels";
import { latestRunEvents } from "@/features/bandeja/pipeline";

export interface DecisionChipsProps {
  events: ThreadEvent[];
  analysis: Analysis | null;
  runId: string | null;
}

interface Chip {
  key: string;
  label: string;
  variant: BadgeVariant;
  node: string;
  state: "ok" | "flagged" | "blocked" | "skipped";
  code?: string;
}

function traceHref(runId: string, node: string): string {
  return `/trazas?run=${encodeURIComponent(runId)}#trace-span-${node}`;
}

export function DecisionChips({ events, analysis, runId }: DecisionChipsProps) {
  const t = useT();
  const scoped = latestRunEvents(events);
  if (scoped.length === 0 && !analysis) {
    return null;
  }

  const analysisPolicy = (analysis?.policy ?? {}) as Record<string, unknown>;
  const injection = scoped.find(
    (event) => event.event === "guardrail.injection",
  );
  const injectionFlagged =
    Boolean(injection) ||
    (analysis?.risk_flags ?? []).some(
      (flag) => flag.startsWith("injection_") || flag === "zero_width_text",
    );
  const intent = [...scoped]
    .reverse()
    .find((event) => event.event === "intent.classified");
  const identity = [...scoped]
    .reverse()
    .find((event) => event.event.startsWith("identity."));
  const tools = scoped.filter(
    (event) => event.event === "tool.called" || event.event === "tool.blocked",
  );
  const policy = [...scoped]
    .reverse()
    .find(
      (event) =>
        event.event === "policy.decision" || event.event === "policy.decided",
    );
  const policyOutcome =
    (typeof policy?.payload.outcome === "string"
      ? policy.payload.outcome
      : undefined) ??
    (typeof analysisPolicy.outcome === "string"
      ? analysisPolicy.outcome
      : undefined);
  const policyRule =
    (typeof policy?.payload.rule_id === "string"
      ? policy.payload.rule_id
      : undefined) ??
    (typeof analysisPolicy.rule_id === "string"
      ? analysisPolicy.rule_id
      : undefined);
  const blockedOutput =
    scoped.some((event) => event.event === "policy.blocked_output") ||
    policyOutcome === "suppress" ||
    policyOutcome === "quarantine" ||
    (analysis?.risk_flags ?? []).includes("output_blocked");

  const chips: Chip[] = [];
  if (injectionFlagged) {
    chips.push({
      key: "input",
      label: t("decisions.inputGuardFlagged"),
      variant: "warning",
      node: "detect_injection",
      state: "flagged",
    });
  } else if (scoped.length > 0) {
    chips.push({
      key: "input",
      label: t("decisions.inputGuard"),
      variant: "success",
      node: "triage",
      state: "ok",
    });
  }
  const intentCode =
    (typeof intent?.payload.intent === "string"
      ? intent.payload.intent
      : undefined) ?? analysis?.intent;
  const intentConfidence = formatPercent(
    typeof intent?.payload.confidence === "number"
      ? intent.payload.confidence
      : (analysis?.intent_confidence ?? 0),
  );
  if (intentCode) {
    chips.push({
      key: "intent",
      label: t("decisions.intent", {
        value: t(`intents.${intentCode as "otro"}`),
        confidence: intentConfidence,
      }),
      variant: "info",
      node: "classify",
      state: "ok",
      code: intentCode,
    });
  }
  const analysisIdentity =
    typeof analysis?.identity?.status === "string"
      ? analysis.identity.status
      : "not_requested";
  const identityStatus = identity
    ? identity.event.replace("identity.", "")
    : analysisIdentity;
  if (identity || analysisIdentity !== "not_requested") {
    const variant: BadgeVariant =
      identityStatus === "verified"
        ? "success"
        : identityStatus === "locked"
          ? "danger"
          : "warning";
    const labelKey =
      identityStatus === "verified"
        ? "decisions.identityVerified"
        : identityStatus === "failed"
          ? "decisions.identityFailed"
          : identityStatus === "locked"
            ? "decisions.identityLocked"
            : "decisions.identityNotRequested";
    chips.push({
      key: "identity",
      label: t(labelKey),
      variant,
      node: "verify_identity",
      state:
        identityStatus === "verified"
          ? "ok"
          : identityStatus === "locked"
            ? "blocked"
            : "flagged",
      code: identityLabel(identityStatus, t),
    });
  } else if (analysis) {
    chips.push({
      key: "identity",
      label: t("decisions.identityNotRequested"),
      variant: "neutral",
      node: "verify_identity",
      state: "skipped",
    });
  }
  if (tools.length > 0) {
    const blocked = tools.some((event) => event.event === "tool.blocked");
    chips.push({
      key: "tool",
      label: t("decisions.tool", {
        name: tools
          .map((event) => toolLabel(String(event.payload.tool ?? "tool"), t))
          .join(", "),
      }),
      variant: blocked ? "danger" : "accent",
      node: "agent_draft",
      state: blocked ? "blocked" : "ok",
    });
  }
  if (policy || policyOutcome) {
    chips.push({
      key: "policy",
      label: t("decisions.policy", {
        rule: policyRule || "—",
        outcome: outcomeLabel(policyOutcome ?? "", t),
      }),
      variant:
        policyOutcome === "auto_send"
          ? "success"
          : policyOutcome === "suppress" || policyOutcome === "quarantine"
            ? "danger"
            : "warning",
      node: "decide_policy",
      state:
        policyOutcome === "auto_send"
          ? "ok"
          : policyOutcome === "suppress" || policyOutcome === "quarantine"
            ? "blocked"
            : "flagged",
      code: policyOutcome,
    });
  }
  if (blockedOutput) {
    chips.push({
      key: "output",
      label: t("decisions.outputGuardBlocked"),
      variant: "danger",
      node: "send_auto",
      state: "blocked",
    });
  } else if (chips.length > 0) {
    chips.push({
      key: "output",
      label: t("decisions.outputGuard"),
      variant: "success",
      node: policyOutcome === "auto_send" ? "send_auto" : "queue_draft",
      state: "ok",
    });
  }

  if (chips.length === 0) {
    return null;
  }

  return (
    <div
      data-testid="decision-chips"
      aria-label={t("decisions.title")}
      className="flex flex-wrap items-center gap-1"
    >
      {chips.map((chip, index) => {
        const content = (
          <Badge variant={chip.variant} title={chip.code ?? chip.label}>
            {chip.label}
          </Badge>
        );
        return (
          <span key={chip.key} className="inline-flex items-center gap-1">
            {index > 0 ? (
              <span aria-hidden className="text-caption text-text-subtle">
                →
              </span>
            ) : null}
            {runId ? (
              <Link
                to={traceHref(runId, chip.node)}
                data-state={chip.state}
                title={t("decisions.traceLink")}
                className="rounded-[999px] focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
              >
                {content}
              </Link>
            ) : (
              <span data-state={chip.state} title={t("decisions.noTrace")}>
                {content}
              </span>
            )}
          </span>
        );
      })}
    </div>
  );
}
