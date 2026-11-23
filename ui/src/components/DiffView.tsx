import { cn } from "@/components/cn";

export interface DiffSegment {
  op: "equal" | "insert" | "delete";
  text: string;
}

export interface DiffStats {
  added: number;
  removed: number;
}

export interface DiffViewProps {
  segments: DiffSegment[];
  stats?: DiffStats;
  className?: string;
}

export function DiffView({ segments, stats, className }: DiffViewProps) {
  return (
    <div className={cn("flex flex-col gap-3", className)} data-testid="diff-view">
      <p className="whitespace-pre-wrap rounded-[10px] border border-border bg-surface p-4 text-small leading-[22px] text-text">
        {segments.map((segment, index) =>
          segment.op === "equal" ? (
            <span key={index}>{segment.text}</span>
          ) : segment.op === "insert" ? (
            <ins
              key={index}
              className="rounded-[2px] bg-success-soft text-success-fg no-underline"
              data-op="insert"
            >
              {segment.text}
            </ins>
          ) : (
            <del
              key={index}
              className="rounded-[2px] bg-danger-soft text-danger-fg"
              data-op="delete"
            >
              {segment.text}
            </del>
          ),
        )}
      </p>
      {stats ? (
        <p className="text-caption tabular-nums text-text-muted">
          +{stats.added} / −{stats.removed}
        </p>
      ) : null}
    </div>
  );
}
