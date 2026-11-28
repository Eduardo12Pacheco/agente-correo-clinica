import { AlertTriangle, Check, Loader2 } from "lucide-react";
import { useState } from "react";

import { cn } from "@/components/cn";
import { useT } from "@/i18n/useT";
import { formatDuration } from "@/lib/format";
import { traceNodeLabel } from "@/features/trazas/nodes";

export interface TraceSpanView {
  node: string;
  duration_ms: number;
  status: string;
  detail?: Record<string, unknown>;
}

export interface TraceTimelineProps {
  spans: TraceSpanView[];
  tokensIn?: number;
  tokensOut?: number;
}

export function TraceTimeline({ spans, tokensIn = 0, tokensOut = 0 }: TraceTimelineProps) {
  const t = useT();
  const [expanded, setExpanded] = useState<string | null>(null);
  const max = Math.max(1, ...spans.map((span) => span.duration_ms));

  return (
    <div className="flex flex-col gap-3">
      {tokensIn || tokensOut ? (
        <p className="text-caption tabular-nums text-text-muted">
          {t("trace.tokens", { input: tokensIn, output: tokensOut })}
        </p>
      ) : null}
      <ol className="flex flex-col gap-2">
        {spans.map((span, index) => {
          const key = `${span.node}-${index}`;
          const isOpen = expanded === key;
          const ok = span.status === "ok" || span.status === "success";
          return (
            <li
              key={key}
              id={`trace-span-${span.node}`}
              className="rounded-[10px] border border-border bg-surface"
            >
              <button
                type="button"
                className="flex w-full items-center gap-3 px-3 py-2 text-left"
                aria-expanded={isOpen}
                onClick={() => setExpanded(isOpen ? null : key)}
              >
                <span
                  className={cn(
                    "flex h-5 w-5 items-center justify-center rounded-full",
                    ok ? "bg-success-soft text-success-fg" : "bg-danger-soft text-danger-fg",
                  )}
                  aria-hidden
                >
                  {ok ? (
                    <Check size={12} strokeWidth={2} />
                  ) : span.status === "running" ? (
                    <Loader2 size={12} strokeWidth={2} className="animate-spin" />
                  ) : (
                    <AlertTriangle size={12} strokeWidth={2} />
                  )}
                </span>
                <span
                  className="flex w-[190px] shrink-0 flex-col leading-tight"
                  title={`${traceNodeLabel(span.node, t)} · ${span.node}`}
                >
                  <span className="truncate text-small text-text">
                    {traceNodeLabel(span.node, t)}
                  </span>
                  <code className="truncate font-mono text-[11px] text-text-subtle">
                    {span.node}
                  </code>
                </span>
                <span className="h-1.5 flex-1 overflow-hidden rounded-[999px] bg-surface-2">
                  <span
                    data-testid="trace-bar"
                    data-duration={span.duration_ms}
                    className={cn(
                      "block h-full rounded-[999px]",
                      ok ? "bg-accent" : "bg-danger",
                    )}
                    style={{ width: `${Math.max(4, (span.duration_ms / max) * 100)}%` }}
                  />
                </span>
                <span className="w-[70px] shrink-0 text-right text-caption tabular-nums text-text-muted">
                  {formatDuration(span.duration_ms)}
                </span>
              </button>
              {isOpen ? (
                <pre tabIndex={0} className="max-h-[240px] overflow-auto border-t border-border p-3 font-mono text-caption text-text-muted scrollbar-thin">
                  {JSON.stringify(span.detail ?? {}, null, 2)}
                </pre>
              ) : null}
            </li>
          );
        })}
      </ol>
      <span className="sr-only">{t("common.actions")}</span>
    </div>
  );
}
