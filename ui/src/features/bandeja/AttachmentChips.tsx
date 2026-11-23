import { Paperclip } from "lucide-react";

import type { Attachment } from "@/api/types";
import { useT } from "@/i18n/useT";
import { formatBytes } from "@/features/bandeja/format";

export function AttachmentChips({ attachments }: { attachments: Attachment[] }) {
  const t = useT();
  if (attachments.length === 0) {
    return null;
  }
  return (
    <section aria-label={t("bandeja.attachments")} className="flex flex-col gap-2">
      {attachments.map((attachment) => (
        <div
          key={`${attachment.filename}-${attachment.size}`}
          className="flex flex-wrap items-center gap-2 rounded-[6px] border border-border bg-surface-2 px-2 py-1.5"
        >
          <Paperclip size={14} strokeWidth={1.5} aria-hidden className="text-text-muted" />
          <span className="text-caption font-medium text-text">{attachment.filename}</span>
          <span className="text-caption text-text-muted">{formatBytes(attachment.size)}</span>
          {attachment.note ? (
            <span className="text-caption text-text-muted">{attachment.note}</span>
          ) : null}
        </div>
      ))}
    </section>
  );
}
