import { Clock } from "lucide-react";

import { Badge } from "@/components/Badge";
import type { BadgeVariant } from "@/components/Badge";
import { useT } from "@/i18n/useT";

const STYLES: Record<string, BadgeVariant> = {
  on_time: "success",
  at_risk: "warning",
  breached: "danger",
};

export interface SlaChipProps {
  state: string;
  dueAt?: string | null;
  now?: Date;
}

export function formatRemaining(dueAt: string, now: Date, format: (h: number, m: number) => string, minutesOnly: (m: number) => string): string {
  const diffMs = new Date(dueAt).getTime() - now.getTime();
  const totalMinutes = Math.max(0, Math.ceil(diffMs / 60_000));
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return hours > 0 ? format(hours, minutes) : minutesOnly(minutes);
}

export function SlaChip({ state, dueAt, now = new Date() }: SlaChipProps) {
  const t = useT();
  const key = state in STYLES ? state : "on_time";
  const label = t(`sla.${key as "on_time" | "at_risk" | "breached"}`);
  const remaining =
    dueAt && key !== "breached"
      ? formatRemaining(
          dueAt,
          now,
          (h, m) => t("sla.hoursMinutes", { h, m }),
          (m) => t("sla.minutes", { m }),
        )
      : null;
  return (
    <Badge variant={STYLES[key]} icon={<Clock size={12} strokeWidth={1.5} aria-hidden />}>
      {remaining ? `${label} · ${remaining}` : label}
    </Badge>
  );
}
