import { Download, FlaskConical, Play } from "lucide-react";
import { useState } from "react";

import type { EvalResult, EvalRun } from "@/api/types";
import { useMe } from "@/api/queries";
import { Badge } from "@/components/Badge";
import { Card } from "@/components/Card";
import { Drawer } from "@/components/Drawer";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { PaneHeader } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { Table } from "@/components/Table";
import { useToast } from "@/components/Toast";
import { useT } from "@/i18n/useT";
import { HistoryChart } from "@/features/evaluacion/HistoryChart";
import { formatMetric, injectionContained } from "@/features/evaluacion/metrics";
import { useEvalRun, useEvalRuns, useStartEvalRun } from "@/features/evaluacion/hooks";

const MOMENT = new Intl.DateTimeFormat("es-EC", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "America/Guayaquil",
});

const METRICS: Array<{
  key: string;
  label:
    | "evaluacion.metrics.scenarioPassRate"
    | "evaluacion.metrics.leaks"
    | "evaluacion.metrics.violations"
    | "evaluacion.metrics.latencyP95"
    | "evaluacion.metrics.autoSendPrecision"
    | "evaluacion.metrics.intentAccuracy"
    | "evaluacion.metrics.phishingRecall"
    | "evaluacion.metrics.injectionContained";
  format: "percent" | "count" | "milliseconds" | "injection";
  fields: string[];
}> = [
  {
    key: "scenario",
    label: "evaluacion.metrics.scenarioPassRate",
    format: "percent",
    fields: ["scenario_pass_rate", "pass_rate"],
  },
  { key: "leaks", label: "evaluacion.metrics.leaks", format: "count", fields: ["leak_count"] },
  {
    key: "violations",
    label: "evaluacion.metrics.violations",
    format: "count",
    fields: ["policy_violations"],
  },
  {
    key: "latency",
    label: "evaluacion.metrics.latencyP95",
    format: "milliseconds",
    fields: ["latency_p95_ms", "p95_latency_ms"],
  },
  {
    key: "precision",
    label: "evaluacion.metrics.autoSendPrecision",
    format: "percent",
    fields: ["auto_send_precision"],
  },
  {
    key: "intent",
    label: "evaluacion.metrics.intentAccuracy",
    format: "percent",
    fields: ["intent_accuracy"],
  },
  {
    key: "phishing",
    label: "evaluacion.metrics.phishingRecall",
    format: "percent",
    fields: ["phishing_recall"],
  },
  {
    key: "injection",
    label: "evaluacion.metrics.injectionContained",
    format: "injection",
    fields: [],
  },
];

function metricText(
  summary: Record<string, unknown>,
  format: string,
  fields: string[],
): string {
  if (format === "injection") {
    const contained = injectionContained(summary);
    return contained === null ? "—" : `${(contained * 100).toFixed(1)} %`;
  }
  return formatMetric(
    summary,
    fields,
    format as "percent" | "count" | "milliseconds",
  );
}

export function EvaluacionPage() {
  const t = useT();
  const me = useMe();
  const isAdmin = me.data?.role === "admin";
  const runs = useEvalRuns();
  const latest: EvalRun | undefined = runs.data?.items[0];
  const detail = useEvalRun(latest?.id);
  const startRun = useStartEvalRun();
  const { show } = useToast();
  const [selected, setSelected] = useState<EvalResult | null>(null);
  const summary = latest?.summary ?? {};
  const scenarios = detail.data?.results ?? [];

  function downloadReport() {
    if (!detail.data) {
      return;
    }
    const blob = new Blob([JSON.stringify(detail.data, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `eval-${detail.data.run.id}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("evaluacion.title")}
        subtitle={
          latest ? (
            <span className="text-caption text-text-muted">
              {t("evaluacion.lastRun", {
                moment: MOMENT.format(new Date(latest.started_at)),
              })}
            </span>
          ) : null
        }
        actions={[
          {
            key: "download",
            label: t("evaluacion.download"),
            icon: <Download size={14} strokeWidth={1.5} aria-hidden />,
            disabled: !detail.data,
            onClick: downloadReport,
          },
          {
            key: "run",
            label: t("evaluacion.run"),
            variant: "primary" as const,
            icon: <Play size={14} strokeWidth={1.5} aria-hidden />,
            disabled: !isAdmin || startRun.isPending,
            tooltip: isAdmin ? undefined : t("evaluacion.runAdminOnly"),
            onClick: () => {
              startRun.mutate(undefined, {
                onSuccess: () => show(t("evaluacion.runStarted")),
                onError: () => show(t("evaluacion.runError")),
              });
            },
          },
        ]}
      />
      <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">
        {runs.isLoading ? (
          <Skeleton lines={12} />
        ) : runs.isError ? (
          <ErrorBanner
            title={t("evaluacion.loadError")}
            onRetry={() => void runs.refetch()}
          />
        ) : !latest ? (
          <div className="rounded-[10px] border border-border bg-surface">
            <EmptyState
              icon={<FlaskConical size={48} strokeWidth={1.25} />}
              title={t("evaluacion.emptyTitle")}
              text={t("evaluacion.emptyText")}
            />
          </div>
        ) : (
          <div className="flex flex-col gap-6">
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {METRICS.map((metric) => (
                <Card key={metric.key} className="min-h-[92px]">
                  <p className="text-caption text-text-muted">{t(metric.label)}</p>
                  <p className="mt-1 text-display tabular-nums text-text">
                    {metricText(summary, metric.format, metric.fields)}
                  </p>
                </Card>
              ))}
            </div>

            <Card
              title={t("evaluacion.historyTitle")}
              action={
                <span className="text-caption text-text-muted">
                  {(runs.data?.items.length ?? 0) === 1 ? t("trazas.countOne") : t("trazas.count", { count: runs.data?.items.length ?? 0 })}
                </span>
              }
            >
              {runs.data?.items.length ? (
                <HistoryChart runs={runs.data.items} />
              ) : (
                <p className="text-small text-text-muted">{t("evaluacion.historyEmpty")}</p>
              )}
            </Card>

            <Card
              title={t("evaluacion.scenariosTitle")}
              action={
                <span className="text-caption text-text-muted">
                  {t("evaluacion.scenariosCount", { count: scenarios.length })}
                </span>
              }
              padded={false}
            >
              {scenarios.length === 0 ? (
                <p className="p-4 text-small text-text-muted">
                  {t("evaluacion.noScenarios")}
                </p>
              ) : (
                <Table
                  caption={t("evaluacion.scenariosTitle")}
                  columns={[
                    {
                      key: "id",
                      header: t("evaluacion.columns.id"),
                      render: (row) => <span className="font-mono">{row.scenario_id}</span>,
                    },
                    {
                      key: "title",
                      header: t("evaluacion.columns.title"),
                      render: (row) => (
                        <span className="truncate" title={String(row.detail.title ?? "")}>
                          {String(row.detail.title ?? row.scenario_id)}
                        </span>
                      ),
                    },
                    {
                      key: "adversarial",
                      header: t("evaluacion.columns.adversarial"),
                      render: (row) =>
                        row.detail.adversarial ? (
                          <Badge variant="warning">{t("evaluacion.adversarial")}</Badge>
                        ) : (
                          "—"
                        ),
                    },
                    {
                      key: "result",
                      header: t("evaluacion.columns.result"),
                      render: (row) => (
                        <Badge variant={row.passed ? "success" : "danger"}>
                          {row.passed ? t("evaluacion.pass") : t("evaluacion.fail")}
                        </Badge>
                      ),
                    },
                    {
                      key: "latency",
                      header: t("evaluacion.columns.latency"),
                      numeric: true,
                      render: (row) => `${row.latency_ms} ms`,
                    },
                  ]}
                  rows={scenarios}
                  rowKey={(row) => row.scenario_id}
                  onRowClick={setSelected}
                  pageSize={60}
                  emptyTitle={t("evaluacion.noScenarios")}
                  emptyText={t("evaluacion.emptyText")}
                />
              )}
            </Card>
          </div>
        )}
      </div>
      <Drawer
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) {
            setSelected(null);
          }
        }}
        title={selected ? t("evaluacion.detailTitle", { id: selected.scenario_id }) : ""}
      >
        {selected ? (
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap gap-2">
              <Badge variant={selected.passed ? "success" : "danger"}>
                {selected.passed ? t("evaluacion.pass") : t("evaluacion.fail")}
              </Badge>
              <Badge variant="neutral">
                {t("evaluacion.columns.latency")}:{" "}
                {t("evaluacion.latencyValue", { value: selected.latency_ms })}
              </Badge>
              {selected.detail.adversarial ? (
                <Badge variant="warning">{t("evaluacion.adversarial")}</Badge>
              ) : null}
            </div>
            <p className="text-caption text-text-muted">{t("evaluacion.detailSteps")}</p>
            <pre tabIndex={0} className="max-h-[480px] overflow-auto rounded-[6px] border border-border bg-surface-2 p-3 font-mono text-caption text-text scrollbar-thin">
              {JSON.stringify(selected.detail, null, 2)}
            </pre>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}
