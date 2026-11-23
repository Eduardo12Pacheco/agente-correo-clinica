import { FileDiff } from "lucide-react";

import type { DiffSegment } from "@/api/types";
import { Card } from "@/components/Card";
import { DiffView } from "@/components/DiffView";
import { EmptyState } from "@/components/EmptyState";
import { useT } from "@/i18n/useT";

export interface DiffPanelProps {
  segments: DiffSegment[];
  added: number;
  removed: number;
}

export function DiffPanel({ segments, added, removed }: DiffPanelProps) {
  const t = useT();
  if (segments.length === 0) {
    return (
      <EmptyState
        icon={<FileDiff size={48} strokeWidth={1.25} />}
        title={t("borradores.changesEmpty")}
        text={t("borradores.changesEmptyText")}
      />
    );
  }
  return (
    <Card>
      <DiffView segments={segments} />
      <p className="mt-2 text-caption tabular-nums text-text-muted">
        {t("borradores.statsWords", { added, removed })}
      </p>
    </Card>
  );
}
