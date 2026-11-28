import { useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { Analysis, HiddenSpan, ThreadEvent, ThreadMessage } from "@/api/types";
import { Avatar } from "@/components/Avatar";
import { Badge } from "@/components/Badge";
import { useT } from "@/i18n/useT";
import { AttachmentChips } from "@/features/bandeja/AttachmentChips";
import { Banners } from "@/features/bandeja/Banners";
import { DecisionChips } from "@/features/bandeja/DecisionChips";
import { formatDateTime } from "@/features/bandeja/format";

export interface MessageCardProps {
  message: ThreadMessage;
  decisionEvents?: ThreadEvent[];
  decisionAnalysis?: Analysis | null;
  decisionRunId?: string | null;
  injectionAuditSeq?: number | null;
}

const INVISIBLE_ONLY = /[\u200b-\u200f\u202a-\u202e\u2060\ufeff]/g;

function hiddenNodes(
  body: string,
  spans: HiddenSpan[],
  auditSeq: number | null | undefined,
  label: string,
  techniqueLabel: (technique: string) => string,
): ReactNode[] {
  const meaningful = spans.filter(
    (span) => span.text.replace(INVISIBLE_ONLY, "").trim().length > 0,
  );
  if (meaningful.length === 0) {
    return [<span key="body">{body}</span>];
  }
  const ordered = meaningful
    .map((span, index) => ({
      span,
      index,
      offset: Math.max(0, Math.min(span.offset ?? body.length, body.length)),
    }))
    .sort((left, right) => left.offset - right.offset || left.index - right.index);
  const nodes: ReactNode[] = [];
  let cursor = 0;
  for (const { span, index, offset } of ordered) {
    if (offset > cursor) {
      nodes.push(<span key={`text-${index}`}>{body.slice(cursor, offset)}</span>);
    }
    const href = auditSeq
      ? `/auditoria?seq=${auditSeq}&event=guardrail.injection`
      : "/auditoria?event=guardrail.injection";
    nodes.push(
      <span key={`hidden-${index}`} className="inline">
        <span
          data-testid="injection-highlight"
          className="rounded-[3px] bg-danger-soft px-1 text-danger-fg line-through decoration-danger"
          title={techniqueLabel(span.technique)}
        >
          {span.text}
        </span>
        <Link
          to={href}
          data-testid="injection-neutralized"
          title={techniqueLabel(span.technique)}
          className="ml-1 inline-flex align-middle rounded-[999px] focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
        >
          <Badge variant="danger">{label}</Badge>
        </Link>
      </span>,
    );
    cursor = offset;
  }
  if (cursor < body.length) {
    nodes.push(<span key="tail">{body.slice(cursor)}</span>);
  }
  return nodes;
}

export function MessageCard({
  message,
  decisionEvents = [],
  decisionAnalysis = null,
  decisionRunId = null,
  injectionAuditSeq = null,
}: MessageCardProps) {
  const t = useT();
  const [quotedOpen, setQuotedOpen] = useState(false);
  const name = message.from_name ?? message.from_addr ?? t("common.unknown");
  const hasQuoted = message.quoted_text.trim().length > 0;
  const isOutbound = message.direction === "out";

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
        <Banners banners={message.banners} direction={isOutbound ? "out" : "in"} />
        <p className="whitespace-pre-wrap break-words text-[14px] leading-[22px] text-text">
          {hiddenNodes(
            message.body_new,
            message.hidden_spans ?? [],
            injectionAuditSeq,
            t("bandeja.neutralized"),
            (technique) => t("bandeja.hiddenTechnique", { technique }),
          )}
        </p>
        {isOutbound ? (
          <DecisionChips
            events={decisionEvents}
            analysis={decisionAnalysis}
            runId={decisionRunId}
          />
        ) : null}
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
