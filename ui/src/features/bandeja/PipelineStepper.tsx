import {
  AlertTriangle,
  ArrowRight,
  Check,
  Clock,
  IdCard,
  Mail,
  MessageSquareText,
  Minus,
  ScrollText,
  Send,
  ShieldAlert,
  ShieldCheck,
  Wrench,
  XCircle,
} from "lucide-react";
import { useState } from "react";

import type { Analysis, ThreadEvent } from "@/api/types";
import { cn } from "@/components/cn";
import { Drawer } from "@/components/Drawer";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { formatClock } from "@/features/bandeja/format";
import {
  intentLabel,
  outcomeLabel,
  reasonView,
  riskFlagLabel,
} from "@/features/bandeja/labels";
import { buildPipeline } from "@/features/bandeja/pipeline";
import type { PipelineStage, StageId, StageState } from "@/features/bandeja/pipeline";
import { eventLabel, SystemEvents } from "@/features/bandeja/SystemEvents";

const STAGE_ICONS: Record<StageId, typeof Mail> = {
  received: Mail,
  security: ShieldAlert,
  intent: MessageSquareText,
  identity: IdCard,
  tools: Wrench,
  policy: ShieldCheck,
  send: Send,
};

const STATE_STYLES: Record<StageState, string> = {
  ok: "border-success/40 bg-success-soft text-success-fg",
  flagged: "border-warning/40 bg-warning-soft text-warning-fg",
  blocked: "border-danger/40 bg-danger-soft text-danger-fg",
  awaiting: "border-warning/40 bg-warning-soft text-warning-fg",
  skipped: "border-border bg-surface-2 text-text-muted",
};

const STATE_ICONS = {
  ok: Check,
  flagged: AlertTriangle,
  blocked: XCircle,
  awaiting: Clock,
  skipped: Minus,
} as const;

const SENSITIVE_KEY = /(email|correo|phone|telefono|cedula|token|password|secret|authorization)/i;
const EMAIL = /[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}/g;
const PHONE = /\+?\d[\d\s-]{7,}\d/g;
const KEY = /sk-[A-Za-z0-9_-]{8,}/g;

function redactText(value: string): string {
  return value
    .replace(EMAIL, "[correo]")
    .replace(PHONE, "[teléfono]")
    .replace(KEY, "[clave]");
}

function redact(value: unknown, key = ""): unknown {
  if (SENSITIVE_KEY.test(key) && typeof value === "string") {
    return "[redactado]";
  }
  if (typeof value === "string") {
    return redactText(value);
  }
  if (Array.isArray(value)) {
    return value.map((item) => redact(item));
  }
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([name, item]) => [
        name,
        redact(item, name),
      ]),
    );
  }
  return value;
}

function toolNames(stage: PipelineStage): string[] {
  return [...(stage.tools ?? []), ...(stage.blockedTools ?? [])];
}

export interface PipelineStepperProps {
  events: ThreadEvent[];
  analysis: Analysis | null;
  now: Date;
  compact?: boolean;
}

export function PipelineStepper({
  events,
  analysis,
  now,
  compact = false,
}: PipelineStepperProps) {
  const t = useT();
  const [selected, setSelected] = useState<StageId | null>(null);
  const [logOpen, setLogOpen] = useState(false);
  const stages = buildPipeline(events, analysis);
  const selectedStage = stages.find((stage) => stage.id === selected) ?? null;

  function stageSummary(stage: PipelineStage): string {
    switch (stage.id) {
      case "received":
        return t("pipeline.receivedAt", {
          time: formatClock(stage.events[0]?.ts ?? now.toISOString()),
        });
      case "security": {
        if (stage.state === "blocked") {
          return t("pipeline.securityQuarantined");
        }
        if (stage.state === "flagged") {
          const count = Math.max(1, stage.flags?.length ?? 1);
          return count === 1
            ? t("pipeline.securityFlaggedOne")
            : t("pipeline.securityFlagged", { count });
        }
        return t("pipeline.securityClean");
      }
      case "intent":
        return stage.intent
          ? t("pipeline.intentValue", {
              intent: intentLabel(stage.intent, t),
              confidence: Math.round((stage.confidence ?? 0) * 100),
            })
          : t("pipeline.states.skipped");
      case "identity": {
        const key: TranslationKey =
          stage.identity === "verified"
            ? "pipeline.identityVerified"
            : stage.identity === "failed"
              ? "pipeline.identityFailed"
              : stage.identity === "locked"
                ? "pipeline.identityLocked"
                : stage.identity === "unverified" || stage.identity === "checked"
                  ? "pipeline.identityUnverified"
                  : "pipeline.identityNotRequested";
        return t(key);
      }
      case "tools": {
        if (stage.state === "blocked") {
          return t("pipeline.toolsBlocked");
        }
        const names = toolNames(stage);
        return names.length > 0
          ? t("pipeline.toolsCalled", { count: names.length })
          : t("pipeline.toolsNone");
      }
      case "policy": {
        const outcome = stage.outcome
          ? outcomeLabel(stage.outcome, t)
          : t("pipeline.policyPending");
        const reasonCode = stage.reasons?.[0];
        let reason = "";
        if (reasonCode) {
          if (reasonCode.startsWith("flag=")) {
            reason = riskFlagLabel(reasonCode.slice("flag=".length), t);
          } else {
            reason = reasonView(reasonCode, t).label;
          }
        }
        const head = [stage.ruleId, outcome].filter(Boolean).join(" · ");
        return reason ? `${head} — ${reason}` : head;
      }
      case "send":
        switch (stage.sendKind) {
          case "blocked":
            return t("pipeline.sendBlocked");
          case "approval":
            return t("pipeline.sendAwaiting");
          case "auto":
            return t("pipeline.sendAuto");
          default:
            return t("pipeline.sendNone");
        }
      default:
        return t("pipeline.states.skipped");
    }
  }

  return (
    <section
      data-testid="pipeline-stepper"
      aria-label={t("pipeline.title")}
      className={cn(
        compact
          ? "min-w-0"
          : "sticky top-0 z-10 border-b border-border bg-bg/95 px-4 pb-2 pt-2 backdrop-blur",
      )}
    >
      {compact ? null : (
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-section-label text-text-muted">{t("pipeline.title")}</h2>
        <button
          type="button"
          onClick={() => setLogOpen(true)}
          className="flex h-7 items-center gap-1 rounded-[6px] px-2 text-caption text-text-muted transition-colors hover:bg-surface-2 hover:text-text focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
        >
          <ScrollText size={13} strokeWidth={1.5} aria-hidden />
          {t("pipeline.fullLog")} ({events.length})
        </button>
      </div>
      )}
      <ol
        className={cn(
          compact
            ? "flex flex-col gap-1.5"
            : "mt-2 flex items-stretch gap-1 overflow-x-auto pb-1 scrollbar-thin",
        )}
      >
        {stages.map((stage, index) => {
          const Icon = STAGE_ICONS[stage.id];
          const StateIcon = STATE_ICONS[stage.state];
          const summary = stageSummary(stage);
          return (
            <li
              key={stage.id}
              className={cn(
                compact
                  ? "flex items-center gap-2"
                  : "flex min-w-[86px] flex-1 items-center gap-1",
              )}
            >
              <button
                type="button"
                data-testid={`pipeline-stage-${stage.id}`}
                data-state={stage.state}
                aria-expanded={selected === stage.id}
                aria-label={`${t(`pipeline.stages.${stage.id}`)}: ${summary}`}
                title={summary}
                onClick={() => setSelected(selected === stage.id ? null : stage.id)}
                className={cn(
                  "group rounded-[6px] transition-colors focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
                  compact
                    ? "flex w-full items-center gap-2 px-1 py-1 text-left"
                    : "flex min-w-0 flex-1 flex-col items-center gap-1 px-1 py-1.5",
                  selected === stage.id ? "bg-surface-2" : "hover:bg-surface-2",
                )}
              >
                <span
                  className={cn(
                    "relative flex shrink-0 items-center justify-center rounded-full border",
                    compact ? "h-6 w-6" : "h-7 w-7",
                    STATE_STYLES[stage.state],
                  )}
                  aria-hidden
                >
                  <Icon size={compact ? 12 : 14} strokeWidth={1.5} />
                  <span
                    className={cn(
                      "absolute -right-1 -top-1 flex h-3.5 w-3.5 items-center justify-center rounded-full border border-bg",
                      STATE_STYLES[stage.state],
                    )}
                  >
                    <StateIcon size={9} strokeWidth={2.5} />
                  </span>
                </span>
                <span className={compact ? "min-w-0 flex-1" : "contents"}>
                  <span
                    className={cn(
                      "block truncate text-[11px] font-medium leading-4 text-text",
                      !compact && "w-full text-center",
                    )}
                  >
                    {t(`pipeline.stages.${stage.id}`)}
                  </span>
                  <span
                    className={cn(
                      "block truncate text-[11px] leading-4 text-text-muted",
                      !compact && "w-full text-center",
                    )}
                  >
                    {summary}
                  </span>
                </span>
                {compact ? (
                  <span
                    className={cn(
                      "inline-flex h-5 shrink-0 items-center rounded-[999px] border px-2 text-caption",
                      STATE_STYLES[stage.state],
                    )}
                  >
                    {t(`pipeline.states.${stage.state}`)}
                  </span>
                ) : null}
              </button>
              {!compact && index < stages.length - 1 ? (
                <ArrowRight
                  size={11}
                  strokeWidth={1.5}
                  aria-hidden
                  className="hidden shrink-0 text-text-subtle sm:block"
                />
              ) : null}
            </li>
          );
        })}
      </ol>

      {selectedStage ? (
        <div
          data-testid="pipeline-stage-details"
          className="mt-2 rounded-[6px] border border-border bg-surface p-3"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-small font-semibold text-text">
              {t(`pipeline.stages.${selectedStage.id}`)}
            </h3>
            <span className="text-caption text-text-muted">
              {t(`pipeline.states.${selectedStage.state}`)}
            </span>
          </div>
          {selectedStage.events.length === 0 ? (
            <p className="mt-2 text-caption text-text-muted">{t("pipeline.noEvents")}</p>
          ) : (
            <ul className="mt-2 flex flex-col gap-2">
              {selectedStage.events.map((event) => {
                const label = eventLabel(event);
                return (
                  <li key={event.seq} className="flex flex-col gap-1">
                    <div className="flex flex-wrap items-baseline gap-2">
                      <span className="text-caption font-medium text-text">
                        {t(`events.${label.key}`)}
                        {label.tool ? `: ${label.tool}` : ""}
                      </span>
                      <span className="font-mono text-[11px] text-text-subtle">
                        {formatClock(event.ts)}
                      </span>
                    </div>
                    <pre className="max-h-40 overflow-auto rounded-[6px] border border-border bg-surface-2 p-2 font-mono text-[11px] leading-4 text-text-muted scrollbar-thin">
                      {JSON.stringify(redact(event.payload), null, 2)}
                    </pre>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : null}

      <Drawer
        open={logOpen}
        onOpenChange={setLogOpen}
        title={t("pipeline.fullLogTitle")}
      >
        <SystemEvents events={events} />
      </Drawer>
    </section>
  );
}
