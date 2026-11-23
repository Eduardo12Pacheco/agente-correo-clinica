import type { AuditEvent } from "@/api/types";
import { Table } from "@/components/Table";
import { useT } from "@/i18n/useT";
import { formatAuditMoment, shortHash } from "@/features/auditoria/format";

export function AuditTable({
  events,
  onOpen,
}: {
  events: AuditEvent[];
  onOpen: (event: AuditEvent) => void;
}) {
  const t = useT();
  return (
    <Table
      caption={t("auditoria.title")}
      columns={[
        {
          key: "ts",
          header: t("auditoria.columns.time"),
          render: (row) => <span className="tabular-nums">{formatAuditMoment(row.ts)}</span>,
        },
        { key: "actor", header: t("auditoria.columns.actor") },
        {
          key: "event",
          header: t("auditoria.columns.event"),
          render: (row) => <span className="font-mono text-caption">{row.event}</span>,
        },
        {
          key: "subject",
          header: t("auditoria.columns.subject"),
          render: (row) => (
            <span className="truncate" title={`${row.subject_type} · ${row.subject_id}`}>
              {row.subject_type} · {row.subject_id}
            </span>
          ),
        },
        {
          key: "hash",
          header: t("auditoria.columns.hash"),
          render: (row) => (
            <span className="font-mono text-caption" title={row.hash}>
              {shortHash(row.hash)}
            </span>
          ),
        },
      ]}
      rows={events}
      rowKey={(row) => String(row.seq)}
      onRowClick={onOpen}
      pageSize={50}
      emptyTitle={t("auditoria.emptyTitle")}
      emptyText={t("auditoria.emptyText")}
    />
  );
}
