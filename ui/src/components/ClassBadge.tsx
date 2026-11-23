import { Lock } from "lucide-react";

import { Badge } from "@/components/Badge";
import { useT } from "@/i18n/useT";

const STYLES = {
  P0: "info",
  P1: "warning",
  P2: "warning",
  P3: "danger",
  P4: "danger",
} as const;

export function ClassBadge({ level }: { level: "P0" | "P1" | "P2" | "P3" | "P4" | string }) {
  const t = useT();
  const key = level in STYLES ? (level as keyof typeof STYLES) : "P0";
  return (
    <Badge
      variant={STYLES[key]}
      icon={
        key === "P3" || key === "P4" ? (
          <Lock size={12} strokeWidth={1.5} aria-hidden />
        ) : undefined
      }
      title={t(`classification.${key}`)}
    >
      {t(`classification.${key}`)}
    </Badge>
  );
}
