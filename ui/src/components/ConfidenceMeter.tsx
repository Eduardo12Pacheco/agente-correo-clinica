import { cn } from "@/components/cn";
import { formatPercent } from "@/lib/format";

export interface ConfidenceMeterProps {
  value: number;
  label?: string;
  className?: string;
}

export function ConfidenceMeter({ value, label, className }: ConfidenceMeterProps) {
  const clamped = Math.min(1, Math.max(0, value));
  const percent = Math.round(clamped * 100);
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <div className="flex items-center justify-between gap-2">
        {label ? <span className="text-caption text-text-muted">{label}</span> : null}
        <span className="text-caption tabular-nums text-text">{formatPercent(clamped)}</span>
      </div>
      <div
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-label={label ?? "Confianza"}
        className="h-1.5 w-full overflow-hidden rounded-[999px] bg-surface-2"
      >
        <div
          className={cn(
            "h-full rounded-[999px]",
            percent >= 85 ? "bg-success" : percent >= 60 ? "bg-warning" : "bg-danger",
          )}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  );
}
