import { Mail } from "lucide-react";

import type { SimulatorMessage } from "@/api/types";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { useT } from "@/i18n/useT";
import { AttachmentChips } from "@/features/bandeja/AttachmentChips";
import { KIND_KEYS } from "@/features/simulador/MailList";
import { formatDateTime } from "@/features/bandeja/format";

export interface ReadingPaneProps {
  message: SimulatorMessage | undefined;
  onReply: (message: SimulatorMessage) => void;
}

export function ReadingPane({ message, onReply }: ReadingPaneProps) {
  const t = useT();
  if (!message) {
    return (
      <EmptyState
        icon={<Mail size={48} strokeWidth={1.25} />}
        title={t("simulador.readingEmpty")}
        text={t("simulador.readingEmptyText")}
      />
    );
  }
  const kindKey = KIND_KEYS[message.kind as keyof typeof KIND_KEYS];
  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border px-4">
        <div className="flex min-w-0 flex-col">
          <h2 className="truncate text-h3 text-text" title={message.subject}>
            {message.subject}
          </h2>
          <span className="truncate text-caption text-text-muted">
            {message.from_addr} → {message.to.join(", ")}
          </span>
        </div>
        <Button variant="secondary" size="sm" onClick={() => onReply(message)}>
          {t("simulador.reply")}
        </Button>
      </header>
      <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">
        <article className="flex flex-col gap-3 rounded-[10px] border border-border bg-surface p-4">
          <div className="flex flex-wrap items-center gap-2">
            {kindKey ? (
              <Badge variant="info">{t(`simulador.${kindKey}`)}</Badge>
            ) : (
              <Badge variant="neutral">{t("simulador.kindReply")}</Badge>
            )}
            <time className="text-caption text-text-muted" dateTime={message.date}>
              {formatDateTime(message.date)}
            </time>
          </div>
          <p className="whitespace-pre-wrap break-words text-[14px] leading-[22px] text-text">
            {message.body_text}
          </p>
          <AttachmentChips attachments={message.attachments} />
        </article>
      </div>
    </div>
  );
}
