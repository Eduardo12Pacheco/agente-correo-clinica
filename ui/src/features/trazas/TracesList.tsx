import type { TraceSummary } from "@/api/types";
import { cn } from "@/components/cn";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { formatDuration, formatTraceMoment } from "@/features/trazas/format";

export function TracesList({
  traces,
  selectedId,
  onSelect,
}: {
  traces: TraceSummary[];
  selectedId: string | null;
  onSelect: (trace: TraceSummary) => void;
}) {
  const t = useT();
  return (
    <ul className="flex flex-col gap-1 p-2" aria-label={t("trazas.title")}>
      {traces.map((trace) => {
        const selected = trace.id === selectedId;
        return (
          <li key={trace.id}>
            <button
              type="button"
              aria-current={selected ? "true" : undefined}
              onClick={() => onSelect(trace)}
              className={cn(
                "flex w-full flex-col gap-1 rounded-[6px] border border-transparent px-3 py-2 text-left transition-colors",
                "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
                selected
                  ? "border-accent/40 bg-accent-soft"
                  : "hover:bg-surface-2",
              )}
            >
              <span className="flex items-center justify-between gap-2 text-caption text-text-muted">
                <span className="tabular-nums">{formatTraceMoment(trace.started_at)}</span>
                <span className="tabular-nums">{formatDuration(trace.duration_ms)}</span>
              </span>
              <span className="truncate font-mono text-caption text-text">
                {trace.ticket_number ?? t("trazas.noTicket")}
              </span>
              <span className="flex items-center justify-between gap-2 text-small text-text">
                <span>
                  {trace.intent
                    ? t(`intents.${trace.intent}` as TranslationKey)
                    : t("context.notAvailable")}
                </span>
                <span className="text-caption text-text-muted">
                  {trace.outcome
                    ? t(`trazas.outcomes.${trace.outcome}` as TranslationKey)
                    : t("context.notAvailable")}
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
