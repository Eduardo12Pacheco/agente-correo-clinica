import { Clock } from "lucide-react";

import { Badge } from "@/components/Badge";
import type { BadgeVariant } from "@/components/Badge";
import { useT } from "@/i18n/useT";

const STYLES: Record<string, BadgeVariant> = {
  on_time: "success",
  at_risk: "warning",
  breached: "danger",
};

export type SlaRemaining =
  | { kind: "on_time" }
  | { kind: "days"; days: number; hours: number }
  | { kind: "hours"; hours: number; minutes: number }
  | { kind: "minutes"; minutes: number; seconds: number }
  | { kind: "expired" };

export interface SlaChipProps {
  state: string;
  dueAt?: string | null;
  now?: Date;
}

const HOUR = 3_600;
const DAY = 24 * HOUR;

/** Countdown rules of DESIGN §9 (48 h hides the number, then days/hours/mm:ss). */
export function remainingParts(dueAt: string, now: Date): SlaRemaining {
  const due = new Date(dueAt).getTime();
  if (Number.isNaN(due)) {
    return { kind: "on_time" };
  }
  const diffMs = due - now.getTime();
  if (diffMs <= 0) {
    return { kind: "expired" };
  }
  const totalSeconds = Math.ceil(diffMs / 1000);
  if (totalSeconds >= 2 * DAY) {
    return { kind: "on_time" };
  }
  if (totalSeconds >= DAY) {
    const totalHours = Math.floor(totalSeconds / HOUR);
    return { kind: "days", days: Math.floor(totalHours / 24), hours: totalHours % 24 };
  }
  if (totalSeconds >= HOUR) {
    return {
      kind: "hours",
      hours: Math.floor(totalSeconds / HOUR),
      minutes: Math.floor((totalSeconds % HOUR) / 60),
    };
  }
  return {
    kind: "minutes",
    minutes: Math.floor(totalSeconds / 60),
    seconds: totalSeconds % 60,
  };
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

export function SlaChip({ state, dueAt, now = new Date() }: SlaChipProps) {
  const t = useT();
  const key = state in STYLES ? state : "on_time";
  const label = t(`sla.${key as "on_time" | "at_risk" | "breached"}`);
  const parts = dueAt && key !== "breached" ? remainingParts(dueAt, now) : null;
  let text = label;
  let variant = STYLES[key];

  if (parts) {
    switch (parts.kind) {
      case "on_time":
        text = label;
        break;
      case "expired":
        text = t("sla.expired");
        variant = "danger";
        break;
      case "days":
        text = `${label} · ${t("sla.daysHours", { d: parts.days, h: parts.hours })}`;
        break;
      case "hours":
        text = `${label} · ${t("sla.hoursMinutes", { h: parts.hours, m: parts.minutes })}`;
        break;
      case "minutes":
        text = `${label} · ${t("sla.minutesSeconds", {
          m: pad(parts.minutes),
          s: pad(parts.seconds),
        })}`;
        variant = parts.minutes < 15 ? "danger" : "warning";
        break;
    }
  }

  return (
    <Badge
      variant={variant}
      icon={<Clock size={12} strokeWidth={1.5} aria-hidden />}
      className="tabular-nums"
    >
      {text}
    </Badge>
  );
}
