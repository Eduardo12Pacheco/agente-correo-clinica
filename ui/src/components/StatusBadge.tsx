import { Badge } from "@/components/Badge";
import type { BadgeVariant } from "@/components/Badge";
import { useT } from "@/i18n/useT";

const STYLES: Record<string, BadgeVariant> = {
  bot: "accent",
  human: "info",
  pending_approval: "warning",
  locked: "danger",
  closed: "neutral",
};

export function StatusBadge({ status }: { status: string }) {
  const t = useT();
  const key = status in STYLES ? status : "closed";
  const label = t(`status.${key as "bot" | "human" | "pending_approval" | "locked" | "closed"}`);
  return <Badge variant={STYLES[key]}>{label}</Badge>;
}
