import { AlertTriangle, ShieldAlert } from "lucide-react";

import { cn } from "@/components/cn";
import { useT } from "@/i18n/useT";

export interface RiskStripProps {
  riskLevel: string;
  flagLabels: string[];
}

export function RiskStrip({ riskLevel, flagLabels }: RiskStripProps) {
  const t = useT();
  if (flagLabels.length === 0) {
    return null;
  }
  const high = riskLevel === "high";
  return (
    <div
      role="status"
      className={cn(
        "flex items-start gap-3 border-b px-4 py-3",
        high
          ? "border-danger/40 bg-danger-soft text-danger-fg"
          : "border-warning/40 bg-warning-soft text-warning-fg",
      )}
    >
      {high ? (
        <ShieldAlert size={20} strokeWidth={1.5} aria-hidden className="mt-0.5 shrink-0" />
      ) : (
        <AlertTriangle size={20} strokeWidth={1.5} aria-hidden className="mt-0.5 shrink-0" />
      )}
      <div className="flex min-w-0 flex-col gap-0.5">
        <p className="text-small font-medium">
          {t(high ? "borradores.riskStripHighTitle" : "borradores.riskStripTitle")}
        </p>
        <p className="text-small">{flagLabels.join(" · ")}</p>
      </div>
    </div>
  );
}
