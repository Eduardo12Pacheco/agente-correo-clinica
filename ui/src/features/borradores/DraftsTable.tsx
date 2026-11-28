import { Badge } from "@/components/Badge";
import { RiskBadge } from "@/components/RiskBadge";
import { SlaChip } from "@/components/SlaChip";
import { Table } from "@/components/Table";
import type { Column } from "@/components/Table";
import type { DraftSummary } from "@/api/types";
import { useT } from "@/i18n/useT";
import { useNow } from "@/hooks/useNow";
import type { TranslationKey } from "@/i18n/useT";
import { formatDateTime } from "@/lib/format";
import { draftStatusVariant } from "@/features/borradores/status";

export interface DraftsTableProps {
  drafts: DraftSummary[];
  onOpen: (draft: DraftSummary) => void;
  emptyActionLabel?: string;
  onEmptyAction?: () => void;
}

export function DraftsTable({
  drafts,
  onOpen,
  emptyActionLabel,
  onEmptyAction,
}: DraftsTableProps) {
  const t = useT();
  const now = useNow();

  const columns: Column<DraftSummary>[] = [
    {
      key: "risk",
      header: t("borradores.columns.risk"),
      render: (draft) => <RiskBadge level={draft.risk_level} />,
    },
    {
      key: "ticket",
      header: t("borradores.columns.ticket"),
      render: (draft) => (
        <span className="whitespace-nowrap font-mono text-caption text-text-muted">
          {draft.ticket ?? "—"}
        </span>
      ),
    },
    {
      key: "from",
      header: t("borradores.columns.from"),
      render: (draft) => (
        <span className="block max-w-[140px] truncate" title={draft.from_addr}>
          {draft.from_addr}
        </span>
      ),
    },
    {
      key: "intent",
      header: t("borradores.columns.intent"),
      render: (draft) =>
        draft.intent ? t(`intents.${draft.intent}` as TranslationKey) : "—",
    },
    {
      key: "subject",
      header: t("borradores.columns.subject"),
      render: (draft) => (
        <span className="block max-w-[160px] truncate" title={draft.subject}>
          {draft.subject}
        </span>
      ),
    },
    {
      key: "sla",
      header: t("borradores.columns.sla"),
      className: "whitespace-nowrap",
      render: (draft) =>
        draft.sla_state ? (
          <SlaChip state={draft.sla_state} dueAt={draft.sla_due_at} now={now} />
        ) : (
          <span className="text-text-muted">—</span>
        ),
    },
    {
      key: "created",
      header: t("borradores.columns.created"),
      render: (draft) => (
        <span className="whitespace-nowrap text-caption text-text-muted">
          {formatDateTime(draft.created_at)}
        </span>
      ),
    },
    {
      key: "status",
      header: t("borradores.columns.status"),
      render: (draft) => (
        <Badge variant={draftStatusVariant(draft.status)}>
          {t(`borradores.statuses.${draft.status}` as TranslationKey)}
        </Badge>
      ),
    },
  ];

  return (
    <Table
      columns={columns}
      rows={drafts}
      rowKey={(draft) => draft.id}
      onRowClick={onOpen}
      emptyTitle={t("borradores.emptyTitle")}
      emptyText={t("borradores.emptyText")}
      emptyActionLabel={emptyActionLabel ?? t("borradores.emptyAction")}
      onEmptyAction={onEmptyAction}
      caption={t("borradores.title")}
    />
  );
}
