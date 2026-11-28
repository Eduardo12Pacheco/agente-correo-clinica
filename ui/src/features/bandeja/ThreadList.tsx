import { Inbox } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { Badge } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { PaneHeader } from "@/components/PaneHeader";
import type { PaneAction } from "@/components/PaneHeader";
import { Select } from "@/components/Select";
import { Skeleton } from "@/components/Skeleton";
import { cn } from "@/components/cn";
import type { ThreadSummary } from "@/api/types";
import { useT } from "@/i18n/useT";
import { ThreadRow } from "@/features/bandeja/ThreadRow";

export interface ThreadFiltersState {
  folder: string;
  status: string;
  q: string;
}

export interface ThreadListProps {
  threads: ThreadSummary[];
  filters: ThreadFiltersState;
  onFiltersChange: (filters: ThreadFiltersState) => void;
  selectedId: string | undefined;
  onSelect: (id: string) => void;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  now: Date;
}

const STATUS_FILTERS = [
  { key: "all", value: "" },
  { key: "bot", value: "bot" },
  { key: "human", value: "human" },
  { key: "pending", value: "pending_approval" },
  { key: "locked", value: "locked" },
] as const;

export function ThreadList({
  threads,
  filters,
  onFiltersChange,
  selectedId,
  onSelect,
  loading,
  error,
  onRetry,
  now,
}: ThreadListProps) {
  const t = useT();
  const navigate = useNavigate();

  const headerActions: PaneAction[] = [
    {
      key: "refresh",
      label: t("bandeja.refresh"),
      onClick: onRetry,
      variant: "ghost",
    },
  ];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("bandeja.title")}
        subtitle={
          <Badge variant="neutral">{threads.length === 1 ? t("bandeja.countOne") : t("bandeja.count", { count: threads.length })}</Badge>
        }
        actions={headerActions}
      />
      <div className="flex flex-col gap-3 border-b border-border p-3">
        <Input
          type="search"
          label={t("common.search")}
          placeholder={t("bandeja.searchPlaceholder")}
          value={filters.q}
          onChange={(event) => onFiltersChange({ ...filters, q: event.target.value })}
        />
        <Select
          label={t("bandeja.folder")}
          value={filters.folder || "INBOX"}
          onValueChange={(value) => onFiltersChange({ ...filters, folder: value })}
          items={[
            { value: "INBOX", label: t("bandeja.folders.inbox") },
            { value: "Cuarentena", label: t("bandeja.folders.quarantine") },
            { value: "Automaticos", label: t("bandeja.folders.automatic") },
            { value: "Cerrados", label: t("bandeja.folders.closed") },
          ]}
        />
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label={t("common.filter")}>
          {STATUS_FILTERS.map((filter) => {
            const active = filters.status === filter.value;
            return (
              <button
                key={filter.key}
                type="button"
                aria-pressed={active}
                onClick={() => onFiltersChange({ ...filters, status: filter.value })}
                className={cn(
                  "h-7 rounded-[999px] px-3 text-caption transition-colors",
                  "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
                  active ? "bg-accent-soft text-accent" : "text-text-muted hover:bg-surface-2",
                )}
              >
                {t(`bandeja.filters.${filter.key}`)}
              </button>
            );
          })}
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto scrollbar-thin">
        {loading ? (
          <div className="flex flex-col gap-3 p-4" aria-label={t("states.loadingLabel")}>
            {Array.from({ length: 6 }).map((_, index) => (
              <Skeleton key={index} lines={3} />
            ))}
          </div>
        ) : error ? (
          <div className="p-3">
            <ErrorBanner onRetry={onRetry} />
          </div>
        ) : threads.length === 0 ? (
          <EmptyState
            icon={<Inbox size={48} strokeWidth={1.25} />}
            title={t("bandeja.emptyTitle")}
            text={t("bandeja.emptyText")}
            actionLabel={t("bandeja.emptyAction")}
            onAction={() => navigate("/simulador")}
          />
        ) : (
          <div aria-label={t("bandeja.title")}>
            {threads.map((thread) => (
              <ThreadRow
                key={thread.id}
                thread={thread}
                selected={thread.id === selectedId}
                now={now}
                onSelect={onSelect}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
