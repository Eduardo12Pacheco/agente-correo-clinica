import { ChevronLeft, ChevronRight, Inbox } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";

import { cn } from "@/components/cn";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { useT } from "@/i18n/useT";

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => ReactNode;
  numeric?: boolean;
  className?: string;
}

export interface TableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  emptyTitle?: string;
  emptyText?: string;
  emptyActionLabel?: string;
  onEmptyAction?: () => void;
  pageSize?: number;
  caption?: string;
  className?: string;
}

export function Table<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
  emptyTitle,
  emptyText,
  emptyActionLabel,
  onEmptyAction,
  pageSize = 50,
  caption,
  className,
}: TableProps<T>) {
  const t = useT();
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(rows.length / pageSize));
  const current = Math.min(page, pages - 1);
  const visible = rows.slice(current * pageSize, current * pageSize + pageSize);

  if (rows.length === 0) {
    return (
      <div className={cn("rounded-[10px] border border-border bg-surface", className)}>
        <EmptyState
          icon={<Inbox size={48} strokeWidth={1.25} />}
          title={emptyTitle ?? t("states.emptyTitle")}
          text={emptyText ?? t("states.emptyText")}
          actionLabel={emptyActionLabel}
          onAction={onEmptyAction}
        />
      </div>
    );
  }

  return (
    <div
      className={cn(
        "overflow-hidden rounded-[10px] border border-border bg-surface",
        className,
      )}
    >
      <div
        className="max-h-[560px] overflow-auto scrollbar-thin"
        tabIndex={0}
        aria-label={caption ?? t("common.actions")}
      >
        <table className="w-full border-collapse text-left">
          {caption ? <caption className="sr-only">{caption}</caption> : null}
          <thead className="sticky top-0 z-10 bg-surface">
            <tr className="border-b border-border">
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  className={cn(
                    "h-9 px-4 text-section-label text-text-muted",
                    column.numeric && "text-right",
                    column.className,
                  )}
                >
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => (
              <tr
                key={rowKey(row)}
                tabIndex={onRowClick ? 0 : undefined}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                onKeyDown={
                  onRowClick
                    ? (event) => {
                        if (event.key === "Enter") {
                          onRowClick(row);
                        }
                      }
                    : undefined
                }
                className={cn(
                  "h-11 border-b border-border last:border-b-0",
                  onRowClick &&
                    "cursor-pointer transition-colors hover:bg-surface-2 focus-visible:bg-surface-2",
                )}
              >
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className={cn(
                      "px-4 text-small text-text",
                      column.numeric && "text-right tabular-nums",
                      column.className,
                    )}
                  >
                    {column.render ? column.render(row) : ((row as Record<string, unknown>)[column.key] as ReactNode)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > pageSize ? (
        <div className="flex items-center justify-between gap-3 border-t border-border px-4 py-2">
          <span className="text-caption text-text-muted">
            {t("common.pageOf", { page: current + 1, pages })}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              disabled={current === 0}
              onClick={() => setPage((value) => Math.max(0, value - 1))}
              leadingIcon={<ChevronLeft size={14} strokeWidth={1.5} aria-hidden />}
            >
              {t("common.previous")}
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={current >= pages - 1}
              onClick={() => setPage((value) => Math.min(pages - 1, value + 1))}
              trailingIcon={<ChevronRight size={14} strokeWidth={1.5} aria-hidden />}
            >
              {t("common.next")}
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
