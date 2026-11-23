import { Activity } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";

import type { TraceSummary } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { PaneHeader } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { TraceTimeline } from "@/components/TraceTimeline";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { TracesList } from "@/features/trazas/TracesList";
import { formatDuration, formatTraceMoment } from "@/features/trazas/format";
import { useTrace, useTraces } from "@/features/trazas/hooks";

export function TrazasPage() {
  const t = useT();
  const navigate = useNavigate();
  const { traceId } = useParams();
  const traces = useTraces();
  const detail = useTrace(traceId);
  const items = traces.data?.items ?? [];
  const selected = items.find((item) => item.id === traceId) ?? null;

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
              {t("trazas.count", { count: items.length })}
            </span>
          ) : null
        }
      />
      <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[360px_minmax(0,1fr)]">
        <div className="min-h-0 overflow-auto border-b border-border scrollbar-thin md:border-b-0 md:border-r">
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
          ) : items.length === 0 ? (
            <EmptyState
              icon={<Activity size={48} strokeWidth={1.25} />}
              title={t("trazas.emptyTitle")}
              text={t("trazas.emptyText")}
            />
          ) : (
            <TracesList traces={items} selectedId={traceId ?? null} onSelect={select} />
          )}
        </div>
        <div className="min-h-0 overflow-auto p-4 scrollbar-thin">
          {detail.isLoading ? (
            <Skeleton lines={10} />
          ) : detail.isError ? (
            <ErrorBanner
              title={t("trazas.loadError")}
              onRetry={() => void detail.refetch()}
            />
          ) : !traceId ? (
            <EmptyState
              icon={<Activity size={48} strokeWidth={1.25} />}
              title={t("trazas.selectTitle")}
              text={t("trazas.selectText")}
            />
          ) : detail.data ? (
            <div className="flex flex-col gap-4">
              <div className="rounded-[10px] border border-border bg-surface p-4">
                <h3 className="text-h3 text-text" title={detail.data.trace.id}>
                  {t("trazas.detailTitle", { id: detail.data.trace.id.slice(0, 8) })}
                </h3>
                <dl className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
                  <div>
                    <dt className="text-caption text-text-muted">
                      {t("trazas.columns.time")}
                    </dt>
                    <dd className="text-small tabular-nums text-text">
                      {formatTraceMoment(detail.data.trace.started_at)}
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
