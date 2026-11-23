import { useState } from "react";

import type { ThreadMessage } from "@/api/types";
import { Avatar } from "@/components/Avatar";
import { useT } from "@/i18n/useT";
import { AttachmentChips } from "@/features/bandeja/AttachmentChips";
import { Banners } from "@/features/bandeja/Banners";
import { formatDateTime } from "@/features/bandeja/format";

export function MessageCard({ message }: { message: ThreadMessage }) {
  const t = useT();
  const [quotedOpen, setQuotedOpen] = useState(false);
  const name = message.from_name ?? message.from_addr ?? t("common.unknown");
  const hasQuoted = message.quoted_text.trim().length > 0;

  return (
    <article className="rounded-[10px] border border-border bg-surface p-4 shadow-[var(--shadow-1)]">
      <header className="flex items-start gap-3">
        <Avatar name={message.from_name} unknown={!message.from_name} size={32} />
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <span className="text-small font-semibold text-text">{name}</span>
            <span className="truncate text-caption text-text-muted">
              {`<${message.from_addr}>`}
            </span>
          </div>
          <span className="text-caption text-text-muted">
            {t("bandeja.to")} {message.to.join(", ")}
          </span>
        </div>
        <time className="shrink-0 text-caption text-text-muted" dateTime={message.date}>
          {formatDateTime(message.date)}
        </time>
      </header>
      <div className="mt-3 flex flex-col gap-3">
        <Banners banners={message.banners} />
        <p className="whitespace-pre-wrap break-words text-[14px] leading-[22px] text-text">
          {message.body_new}
        </p>
        {hasQuoted ? (
          <div className="flex flex-col items-start gap-2">
            <button
              type="button"
              onClick={() => setQuotedOpen((open) => !open)}
              className="text-caption text-accent underline-offset-2 hover:underline focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
              aria-expanded={quotedOpen}
            >
              {quotedOpen ? t("bandeja.quotedHide") : t("bandeja.quotedShow")}
            </button>
            {quotedOpen ? (
              <pre className="w-full whitespace-pre-wrap rounded-[6px] border border-border bg-surface-2 p-3 font-sans text-caption text-text-muted">
                {message.quoted_text}
              </pre>
            ) : null}
          </div>
        ) : null}
        <AttachmentChips attachments={message.attachments} />
      </div>
    </article>
  );
}
