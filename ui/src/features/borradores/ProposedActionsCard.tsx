import { ClipboardList } from "lucide-react";

import type { ProposedAction } from "@/api/types";
import { Card } from "@/components/Card";
import { RiskBadge } from "@/components/RiskBadge";
import { useT } from "@/i18n/useT";

export function ProposedActionsCard({ actions }: { actions: ProposedAction[] }) {
  const t = useT();
  if (actions.length === 0) {
    return null;
  }
  return (
    <Card title={t("borradores.proposedTitle")}>
      <ul className="flex flex-col gap-3">
        {actions.map((action) => (
          <li key={action.idempotency_key} className="flex items-start gap-3">
            <ClipboardList
              size={16}
              strokeWidth={1.5}
              aria-hidden
              className="mt-0.5 shrink-0 text-text-muted"
            />
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <p className="text-small text-text">{action.human_text}</p>
              <p className="text-caption text-text-muted">{t("borradores.proposedHint")}</p>
            </div>
            <RiskBadge level={action.risk} />
          </li>
        ))}
      </ul>
    </Card>
  );
}
