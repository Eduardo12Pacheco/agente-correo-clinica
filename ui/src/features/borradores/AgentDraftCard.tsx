import type { ReactNode } from "react";

import type { Citation } from "@/api/types";
import { Badge } from "@/components/Badge";
import { Card } from "@/components/Card";
import { useT } from "@/i18n/useT";

export interface AgentDraftCardProps {
  body: string;
  citations: Citation[];
}

function renderBody(body: string, citations: Citation[]): ReactNode[] {
  return body.split(/(\[\d+\])/g).map((part, index) => {
    const match = /^\[(\d+)\]$/.exec(part);
    if (!match) {
      return <span key={index}>{part}</span>;
    }
    const n = Number(match[1]);
    const citation = citations.find((item) => item.n === n);
    if (!citation) {
      return <span key={index}>{part}</span>;
    }
    return (
      <Badge
        key={index}
        variant="info"
        className="mx-0.5 align-middle"
        title={citation.title}
      >
        {part}
      </Badge>
    );
  });
}

export function AgentDraftCard({ body, citations }: AgentDraftCardProps) {
  const t = useT();
  return (
    <Card title={t("borradores.agentCard")}>
      <p className="whitespace-pre-wrap text-small leading-[22px] text-text">
        {renderBody(body, citations)}
      </p>
      <div className="mt-4 border-t border-border pt-3">
        <p className="mb-2 text-caption text-text-muted">{t("borradores.citations")}</p>
        {citations.length === 0 ? (
          <p className="text-small text-text-muted">{t("borradores.noCitations")}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {citations.map((citation) => (
              <li key={citation.chunk_id} className="text-caption text-text-muted">
                <span className="mr-1 font-mono text-text-muted">[{citation.n}]</span>
                <span className="text-text">{citation.title}</span>
                <span className="ml-1 text-text-muted">
                  {t("borradores.citationMeta", {
                    doc: citation.doc_id,
                    version: citation.version,
                  })}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
