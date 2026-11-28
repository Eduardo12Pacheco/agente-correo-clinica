import { FileEdit } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import type { DraftSummary } from "@/api/types";
import { Badge } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { PaneHeader } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { cn } from "@/components/cn";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useT } from "@/i18n/useT";
import { DraftsTable } from "@/features/borradores/DraftsTable";
import { useDrafts } from "@/features/borradores/hooks";

type QueueFilter = "pending" | "risk" | "edited" | "sent" | "rejected" | "failed";

const FILTERS: QueueFilter[] = [
  "pending",
  "risk",
  "edited",
  "sent",
  "rejected",
  "failed",
];

function apiStatus(filter: QueueFilter): string {
  if (filter === "risk" || filter === "edited") {
    return "pending";
  }
  return filter;
}

function matches(filter: QueueFilter, draft: DraftSummary): boolean {
  if (filter === "risk") {
    return draft.flags.length > 0 || draft.risk_level !== "low";
  }
  if (filter === "edited") {
    return draft.revision_count > 0;
  }
  return true;
}

function slaValue(draft: DraftSummary): number {
  if (!draft.sla_due_at) {
    return Number.POSITIVE_INFINITY;
  }
  const value = new Date(draft.sla_due_at).getTime();
  return Number.isNaN(value) ? Number.POSITIVE_INFINITY : value;
}

export function BorradoresPage() {
  const t = useT();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<QueueFilter>("pending");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(-1);

  const drafts = useDrafts(apiStatus(filter), query);

  const rows = useMemo(() => {
    const items = (drafts.data?.items ?? []).filter((draft) => matches(filter, draft));
    return [...items].sort((a, b) => slaValue(a) - slaValue(b));
  }, [drafts.data, filter]);

  function open(draft: DraftSummary | undefined) {
    if (draft) {
      navigate(`/borradores/${draft.id}`);
    }
  }

  useHotkeys({
    j: () => setSelected((index) => Math.min(rows.length - 1, index + 1)),
    k: () => setSelected((index) => Math.max(0, index - 1)),
    Enter: () => open(rows[Math.max(0, selected)]),
  });

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("borradores.title")}
        subtitle={
          <Badge variant="neutral">{rows.length === 1 ? t("borradores.countOne") : t("borradores.count", { count: rows.length })}</Badge>
        }
      />
      <div className="flex shrink-0 flex-col gap-3 border-b border-border p-3 md:flex-row md:items-end">
        <div className="w-full md:max-w-[320px]">
          <Input
            type="search"
            label={t("common.search")}
            placeholder={t("borradores.searchPlaceholder")}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setSelected(-1);
            }}
          />
        </div>
        <div
          className="flex flex-wrap items-center gap-1"
          role="group"
          aria-label={t("common.filter")}
        >
          {FILTERS.map((item) => {
            const active = filter === item;
            return (
              <button
                key={item}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  setFilter(item);
                  setSelected(-1);
                }}
                className={cn(
                  "h-7 rounded-[999px] px-3 text-caption transition-colors",
                  "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
                  active ? "bg-accent-soft text-accent" : "text-text-muted hover:bg-surface-2",
                )}
              >
                {t(`borradores.filters.${item}`)}
              </button>
            );
          })}
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">
        {drafts.isLoading ? (
          <div className="flex flex-col gap-3" aria-label={t("states.loadingLabel")}>
            {Array.from({ length: 8 }).map((_, index) => (
              <Skeleton key={index} />
            ))}
          </div>
        ) : drafts.isError ? (
          <ErrorBanner onRetry={() => void drafts.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<FileEdit size={48} strokeWidth={1.25} />}
            title={t("borradores.emptyTitle")}
            text={t("borradores.emptyText")}
            actionLabel={t("borradores.emptyAction")}
            onAction={() => navigate("/simulador")}
          />
        ) : (
          <DraftsTable drafts={rows} onOpen={(draft) => open(draft)} />
        )}
      </div>
    </div>
  );
}
