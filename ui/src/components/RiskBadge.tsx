import { Badge } from "@/components/Badge";
import type { BadgeVariant } from "@/components/Badge";
import { useT } from "@/i18n/useT";

const STYLES: Record<string, BadgeVariant> = {
  low: "success",
  medium: "warning",
  high: "danger",
};

export function RiskBadge({ level }: { level: string }) {
  const t = useT();
  const key = level in STYLES ? level : "low";
  const label = t(`risk.${key as "low" | "medium" | "high"}`);
  return <Badge variant={STYLES[key]}>{label}</Badge>;
}
