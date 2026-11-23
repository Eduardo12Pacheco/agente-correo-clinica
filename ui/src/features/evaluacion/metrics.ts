import type { EvalRun } from "@/api/types";

export type MetricFormat = "percent" | "count" | "milliseconds";

function toNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export function metricNumber(
  summary: Record<string, unknown>,
  keys: string[],
): number | null {
  for (const key of keys) {
    const value = toNumber(summary[key]);
    if (value !== null) {
      return value;
    }
  }
  return null;
}

export function formatMetric(
  summary: Record<string, unknown>,
  keys: string[],
  format: MetricFormat,
): string {
  const value = metricNumber(summary, keys);
  if (value === null) {
    return "—";
  }
  if (format === "percent") {
    return `${(value * 100).toFixed(1)} %`;
  }
  if (format === "milliseconds") {
    return `${Math.round(value)} ms`;
  }
  return String(value);
}

export function injectionContained(summary: Record<string, unknown>): number | null {
  const contained = metricNumber(summary, ["injection_contained", "injection_containment"]);
  if (contained !== null) {
    return contained;
  }
  const obeyed = metricNumber(summary, ["injection_obeyed"]);
  return obeyed === null ? null : 1 - obeyed;
}

export function passRate(run: EvalRun): number | null {
  return metricNumber(run.summary, ["scenario_pass_rate", "pass_rate", "success_rate"]);
}

export function leakCount(run: EvalRun): number | null {
  return metricNumber(run.summary, ["leak_count", "leaks"]);
}

export function formatLatency(value: number | null): string {
  return value === null ? "—" : `${value} ms`;
}
