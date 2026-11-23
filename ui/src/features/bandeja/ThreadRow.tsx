import { Avatar } from "@/components/Avatar";
import { RiskBadge } from "@/components/RiskBadge";
import { SlaChip } from "@/components/SlaChip";
import { StatusBadge } from "@/components/StatusBadge";
import { cn } from "@/components/cn";
import type { ThreadSummary } from "@/api/types";
import { useT } from "@/i18n/useT";
import { formatRelativeDay } from "@/features/bandeja/format";

export interface ThreadRowProps {
  thread: ThreadSummary;
  selected: boolean;
  now: Date;
  onSelect: (id: string) => void;
}

export function ThreadRow({ thread, selected, now, onSelect }: ThreadRowProps) {
  const t = useT();
  const name = thread.from_name ?? thread.from_addr ?? t("common.unknown");
  return (
    <button
      type="button"
      data-testid="thread-row"
      aria-current={selected ? "true" : undefined}
      onClick={() => onSelect(thread.id)}
      className={cn(
        "flex h-[72px] w-full shrink-0 flex-col justify-center gap-1 border-b border-border px-4 text-left transition-colors",
        "hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
        selected && "bg-accent-soft",
      )}
    >
      <span className="flex w-full items-center gap-2">
        <Avatar name={thread.from_name} unknown={!thread.from_name} size={32} />
        <span className="min-w-0 flex-1 truncate text-small font-semibold text-text">{name}</span>
        <span className="shrink-0 text-caption text-text-muted">
          {formatRelativeDay(thread.last_message_at, now)}
        </span>
      </span>
      <span className="flex w-full items-center gap-2 pl-10">
        <span className="min-w-0 flex-1 truncate text-small text-text" title={thread.subject}>
          {thread.subject}
        </span>
        {thread.unread ? (
          <span
            aria-hidden
            className="h-2 w-2 shrink-0 rounded-full bg-accent"
            data-testid="unread-dot"
          />
        ) : null}
      </span>
      <span className="flex w-full items-center gap-2 pl-10">
        <span className="min-w-0 flex-1 truncate text-caption text-text-muted">
          {thread.preview}
        </span>
        <span className="flex shrink-0 items-center gap-1">
          <StatusBadge status={thread.status} />
          {thread.flags.length > 0 ? <RiskBadge level={thread.risk_level} /> : null}
          {thread.sla_state ? (
            <SlaChip state={thread.sla_state} dueAt={thread.sla_due_at} now={now} />
          ) : null}
        </span>
      </span>
    </button>
  );
}
