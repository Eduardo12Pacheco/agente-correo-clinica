import { Activity } from "lucide-react";
import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";

import type { TraceSummary } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { ShortId } from "@/components/ShortId";
import { ErrorBanner } from "@/components/ErrorBanner";
import { PaneHeader } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { TraceTimeline } from "@/components/TraceTimeline";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { TracesList } from "@/features/trazas/TracesList";
import { formatDateTime, formatDuration } from "@/lib/format";
import { useTrace, useTraces } from "@/features/trazas/hooks";

export function TrazasPage() {
  const t = useT();
  const navigate = useNavigate();
  const { traceId } = useParams();
  const [params] = useSearchParams();
  const runParam = params.get("run");
  const traces = useTraces();
  const items = traces.data?.items ?? [];
  const [onlyRequests, setOnlyRequests] = useState(true);
  const visibleItems = runParam
    ? items.filter((item) => item.run_id === runParam)
    : onlyRequests
      ? items.filter((item) => item.message_id)
      : items;
  const selectedByRun = runParam
    ? visibleItems.find((item) => item.run_id === runParam)
    : null;
  const effectiveTraceId = traceId ?? selectedByRun?.id;
  const detail = useTrace(effectiveTraceId);
  const selected = visibleItems.find((item) => item.id === effectiveTraceId) ?? selectedByRun;

  function select(trace: TraceSummary) {
    navigate(`/trazas/${trace.id}`);
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("trazas.title")}
        subtitle={
          traces.data ? (
            <span className="text-caption text-text-muted">
              {visibleItems.length === 1 ? t("trazas.countOne") : t("trazas.count", { count: visibleItems.length })}
            </span>
          ) : null
        }
      />
      <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[360px_minmax(0,1fr)]">
        <div className="flex min-h-0 flex-col border-b border-border md:border-b-0 md:border-r">
          <div
            className="flex shrink-0 items-center gap-1 border-b border-border p-2"
            role="group"
            aria-label={t("trazas.filterLabel")}
          >
            <button
              type="button"
              aria-pressed={onlyRequests}
              onClick={() => setOnlyRequests(true)}
              className={`h-7 rounded-[999px] px-3 text-caption transition-colors focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)] ${
                onlyRequests ? "bg-accent-soft text-accent" : "text-text-muted hover:bg-surface-2"
              }`}
            >
              {t("trazas.filters.withRequest")}
            </button>
            <button
              type="button"
              aria-pressed={!onlyRequests}
              onClick={() => setOnlyRequests(false)}
              className={`h-7 rounded-[999px] px-3 text-caption transition-colors focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)] ${
                !onlyRequests ? "bg-accent-soft text-accent" : "text-text-muted hover:bg-surface-2"
              }`}
            >
              {t("trazas.filters.all")}
            </button>
          </div>
          <div className="min-h-0 flex-1 overflow-auto scrollbar-thin">
          {traces.isLoading ? (
            <div className="flex flex-col gap-2 p-4">
              <Skeleton lines={8} />
            </div>
          ) : traces.isError ? (
            <div className="p-4">
              <ErrorBanner
                title={t("trazas.loadError")}
                onRetry={() => void traces.refetch()}
              />
            </div>
          ) : visibleItems.length === 0 ? (
            <EmptyState
              icon={<Activity size={48} strokeWidth={1.25} />}
              title={t("trazas.emptyTitle")}
              text={t("trazas.emptyText")}
            />
          ) : (
            <TracesList traces={visibleItems} selectedId={effectiveTraceId ?? null} onSelect={select} />
          )}
          </div>
        </div>
        <div className="min-h-0 overflow-auto p-4 scrollbar-thin">
          {detail.isLoading ? (
            <Skeleton lines={10} />
          ) : detail.isError ? (
            <ErrorBanner
              title={t("trazas.loadError")}
              onRetry={() => void detail.refetch()}
            />
          ) : !effectiveTraceId ? (
            <EmptyState
              icon={<Activity size={48} strokeWidth={1.25} />}
              title={t("trazas.selectTitle")}
              text={t("trazas.selectText")}
            />
          ) : detail.data ? (
            <div className="flex flex-col gap-4">
              <div className="rounded-[10px] border border-border bg-surface p-4">
                <h3 className="flex items-baseline gap-2 text-h3 text-text">
                  <span>{t("trazas.detailTitle")}</span>
                  <ShortId value={detail.data.trace.id} />
                </h3>
                <dl className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
                  <div>
                    <dt className="text-caption text-text-muted">
                      {t("trazas.columns.time")}
                    </dt>
                    <dd className="text-small tabular-nums text-text">
                      {formatDateTime(detail.data.trace.started_at)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-caption text-text-muted">
                      {t("trazas.columns.ticket")}
                    </dt>
                    <dd className="font-mono text-small text-text">
                      {detail.data.trace.ticket_number ?? t("trazas.noTicket")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-caption text-text-muted">
                      {t("trazas.columns.outcome")}
                    </dt>
                    <dd className="text-small text-text">
                      {detail.data.trace.outcome
                        ? t(`trazas.outcomes.${detail.data.trace.outcome}` as TranslationKey)
                        : t("context.notAvailable")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-caption text-text-muted">
                      {t("trazas.columns.duration")}
                    </dt>
                    <dd className="text-small tabular-nums text-text">
                      {formatDuration(detail.data.trace.duration_ms)}
                    </dd>
                  </div>
                </dl>
              </div>
              <div className="rounded-[10px] border border-border bg-surface p-4">
                <TraceTimeline
                  spans={detail.data.spans}
                  tokensIn={detail.data.trace.tokens_in}
                  tokensOut={detail.data.trace.tokens_out}
                />
              </div>
            </div>
          ) : selected ? (
            <Skeleton lines={10} />
          ) : null}
        </div>
      </div>
    </div>
  );
}
