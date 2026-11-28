import { useNavigate } from "react-router-dom";

import type { DraftSummary } from "@/api/types";
import { Button } from "@/components/Button";
import { SlaChip } from "@/components/SlaChip";
import { useT } from "@/i18n/useT";

export interface DraftFooterProps {
  draft: DraftSummary;
  now: Date;
}

export function DraftFooter({ draft, now }: DraftFooterProps) {
  const t = useT();
  const navigate = useNavigate();
  return (
    <footer data-testid="draft-footer" className="sticky bottom-0 z-10 flex h-[72px] shrink-0 items-center justify-between gap-3 border-t border-border bg-surface px-4">
      <div className="flex min-w-0 flex-col gap-1">
        <span className="flex min-w-0 items-center gap-2">
          <span className="shrink-0 text-small font-medium text-text">
            {t("bandeja.draftPending")}
          </span>
          <span className="truncate text-small text-text-muted">{draft.subject}</span>
        </span>
        {draft.sla_state ? (
          <span>
            <SlaChip state={draft.sla_state} dueAt={draft.sla_due_at} now={now} />
          </span>
        ) : null}
      </div>
      <Button
        variant="primary"
        size="md"
        onClick={() => navigate(`/borradores/${draft.id}`)}
      >
        {t("bandeja.reviewDraft")}
      </Button>
    </footer>
  );
}
