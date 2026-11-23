import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip as ChartTooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { EvalRun } from "@/api/types";
import { useT } from "@/i18n/useT";
import { leakCount, passRate } from "@/features/evaluacion/metrics";

export function HistoryChart({ runs }: { runs: EvalRun[] }) {
  const t = useT();
  const ordered = [...runs].reverse();
  const data = ordered.map((run, index) => ({
    run: `#${index + 1}`,
    passRate:
      passRate(run) === null ? null : Math.round((passRate(run) ?? 0) * 1000) / 10,
    leaks: leakCount(run),
  }));

  return (
    <div data-testid="eval-history">
      <div className="h-[240px] w-full" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
            <XAxis dataKey="run" tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
            <YAxis
              yAxisId="left"
              domain={[0, 100]}
              tick={{ fontSize: 11, fill: "var(--text-muted)" }}
            />
            <YAxis
              yAxisId="right"
              orientation="right"
              allowDecimals={false}
              tick={{ fontSize: 11, fill: "var(--text-muted)" }}
            />
            <ChartTooltip
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                fontSize: 12,
              }}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Line
              yAxisId="left"
              type="monotone"
              dataKey="passRate"
              name={t("evaluacion.historyPassRate")}
              stroke="var(--accent)"
              strokeWidth={2}
              dot={false}
            />
            <Line
              yAxisId="right"
              type="monotone"
              dataKey="leaks"
              name={t("evaluacion.historyLeaks")}
              stroke="var(--danger)"
              strokeWidth={2}
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>{t("evaluacion.historyTitle")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("trazas.columns.time")}</th>
            <th scope="col">{t("evaluacion.historyPassRate")}</th>
            <th scope="col">{t("evaluacion.historyLeaks")}</th>
          </tr>
        </thead>
        <tbody>
          {ordered.map((run, index) => (
            <tr key={run.id}>
              <td>{`#${index + 1}`}</td>
              <td>{passRate(run) === null ? "—" : `${((passRate(run) ?? 0) * 100).toFixed(1)} %`}</td>
              <td>{leakCount(run) ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
