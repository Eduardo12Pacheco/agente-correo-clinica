import { Avatar } from "@/components/Avatar";
import { Badge } from "@/components/Badge";
import { RiskBadge } from "@/components/RiskBadge";
import { SlaChip } from "@/components/SlaChip";
import { StatusBadge } from "@/components/StatusBadge";
import { cn } from "@/components/cn";
import type { ThreadSummary } from "@/api/types";
import { useT } from "@/i18n/useT";
import { formatRelativeDay } from "@/features/bandeja/format";
import type { ReactNode } from "react";

export interface ThreadRowProps {
  thread: ThreadSummary;
  selected: boolean;
  now: Date;
  onSelect: (id: string) => void;
}

const RISK_LEVELS = ["low", "medium", "high"] as const;
const SLA_STATES = ["on_time", "at_risk", "breached"] as const;

export function ThreadRow({ thread, selected, now, onSelect }: ThreadRowProps) {
  const t = useT();
  const name = thread.from_name ?? thread.from_addr ?? t("common.unknown");
  const riskLevel = RISK_LEVELS.find((level) => level === thread.risk_level) ?? "low";
  const slaState = SLA_STATES.find((state) => state === thread.sla_state);
  const extraBadges: Array<{ key: string; label: string; node: ReactNode }> = [];
  if (thread.flags.length > 0) {
    extraBadges.push({
      key: "risk",
      label: t(`risk.${riskLevel}`),
      node: <RiskBadge level={thread.risk_level} />,
    });
  }
  if (slaState && thread.sla_due_at) {
    extraBadges.push({
      key: "sla",
      label: t(`sla.${slaState}`),
      node: <SlaChip state={thread.sla_state ?? "on_time"} dueAt={thread.sla_due_at} now={now} />,
    });
  }
  const visibleExtra = extraBadges.slice(0, 1);
  const collapsed = extraBadges.slice(1);

  return (
    <button
      type="button"
      data-testid="thread-row"
      aria-current={selected ? "true" : undefined}
      onClick={() => onSelect(thread.id)}
      className={cn(
        "flex min-h-[84px] w-full shrink-0 flex-col gap-1.5 border-b border-border px-4 py-3 text-left",
        "hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
        selected && "bg-accent-soft",
      )}
    >
      <span className="flex w-full items-start gap-2">
        <Avatar name={thread.from_name} unknown={!thread.from_name} size={32} />
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="flex w-full min-w-0 items-center gap-2">
            <span className="min-w-0 flex-1 truncate text-small font-semibold text-text" title={name}>
              {name}
            </span>
            {thread.unread ? (
              <span
                aria-hidden
                className="h-2 w-2 shrink-0 rounded-full bg-accent"
                data-testid="unread-dot"
              />
            ) : null}
            <span className="shrink-0 text-caption text-text-muted">
              {formatRelativeDay(thread.last_message_at, now)}
            </span>
          </span>
          <span className="flex w-full min-w-0 items-center gap-2">
            <span
              className="min-w-0 flex-1 truncate text-small text-text"
              title={thread.subject}
              data-testid="thread-subject"
            >
              {thread.subject}
            </span>
            <StatusBadge status={thread.status} />
          </span>
        </span>
      </span>
      <span className="flex w-full min-w-0 items-center gap-2 pl-10">
        <span
          className="min-w-0 flex-1 truncate text-caption text-text-muted"
          title={thread.preview}
          data-testid="thread-preview"
        >
          {thread.preview}
        </span>
        <span className="flex shrink-0 items-center gap-1">
          {visibleExtra.map((badge) => (
            <span key={badge.key} className="flex shrink-0 items-center">
              {badge.node}
            </span>
          ))}
          {collapsed.length > 0 ? (
            <Badge title={collapsed.map((badge) => badge.label).join(" · ")}>
              {`+${collapsed.length}`}
            </Badge>
          ) : null}
        </span>
      </span>
    </button>
  );
}
