import { Inbox } from "lucide-react";

import type { SimulatorMessage } from "@/api/types";
import { Avatar } from "@/components/Avatar";
import { Badge } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Skeleton } from "@/components/Skeleton";
import { cn } from "@/components/cn";
import { useT } from "@/i18n/useT";
import { formatRelativeDay } from "@/features/bandeja/format";

export type SimulatorFolder = "INBOX" | "Enviados";

export const KIND_KEYS = {
  auto: "kindAuto",
  ack: "kindAck",
  reply: "kindReply",
} as const;

export interface MailListProps {
  items: SimulatorMessage[];
  folder: SimulatorFolder;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onFolderChange: (folder: SimulatorFolder) => void;
  onCompose: () => void;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  now: Date;
}

export function MailList({
  items,
  folder,
  selectedId,
  onSelect,
  onFolderChange,
  onCompose,
  loading,
  error,
  onRetry,
  now,
}: MailListProps) {
  const t = useT();
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div role="tablist" className="flex h-14 shrink-0 items-center gap-1 border-b border-border px-2">
        {(["INBOX", "Enviados"] as const).map((value) => {
          const active = folder === value;
          return (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onFolderChange(value)}
              className={cn(
                "h-8 rounded-[6px] px-3 text-small transition-colors",
                active ? "bg-accent-soft text-accent" : "text-text-muted hover:bg-surface-2",
              )}
            >
              {value === "INBOX" ? t("simulador.inbox") : t("simulador.sent")}
            </button>
          );
        })}
      </div>
      <div className="min-h-0 flex-1 overflow-auto scrollbar-thin">
        {loading ? (
          <div className="flex flex-col gap-3 p-4" aria-label={t("states.loadingLabel")}>
            {Array.from({ length: 5 }).map((_, index) => (
              <Skeleton key={index} lines={3} />
            ))}
          </div>
        ) : error ? (
          <div className="p-3">
            <ErrorBanner onRetry={onRetry} />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Inbox size={48} strokeWidth={1.25} />}
            title={
              folder === "INBOX"
                ? t("simulador.emptyInbox")
                : t("simulador.emptySent")
            }
            text={
              folder === "INBOX"
                ? t("simulador.emptyInboxText")
                : t("simulador.emptySentText")
            }
            actionLabel={t("simulador.emptyAction")}
            onAction={onCompose}
          />
        ) : (
          <div aria-label={t("simulador.title")}>
            {items.map((message) => {
              const kindKey = KIND_KEYS[message.kind as keyof typeof KIND_KEYS];
              const sender =
                message.from_name ??
                (message.direction === "out"
                  ? t("simulador.clinicSender")
                  : message.from_addr);
              return (
                <button
                  key={message.id}
                  type="button"
                  data-testid="sim-mail-row"
                  aria-current={selectedId === message.id ? "true" : undefined}
                  onClick={() => onSelect(message.id)}
                  className={cn(
                    "flex h-16 w-full flex-col justify-center gap-1 border-b border-border px-3 text-left transition-colors",
                    "hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
                    selectedId === message.id && "bg-accent-soft",
                  )}
                >
                  <span className="flex w-full items-center gap-2">
                    <Avatar name={sender} size={24} />
                    <span
                      className="min-w-0 flex-1 truncate text-caption text-text-muted"
                      title={message.from_addr}
                    >
                      {sender}
                    </span>
                    <span className="shrink-0 text-caption text-text-muted">
                      {formatRelativeDay(message.date, now)}
                    </span>
                  </span>
                  <span className="flex w-full items-center gap-2">
                    <span className="min-w-0 flex-1 truncate text-small font-medium text-text">
                      {message.subject}
                    </span>
                    {kindKey ? (
                      <Badge variant="info">{t(`simulador.${kindKey}`)}</Badge>
                    ) : null}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
