import type { AuditEvent } from "@/api/types";
import { Table } from "@/components/Table";
import { useT } from "@/i18n/useT";
import { ShortId } from "@/components/ShortId";
import { formatDateTime } from "@/lib/format";
import { actorView, subjectTypeLabel } from "@/features/bandeja/labels";
import { eventLabel } from "@/features/bandeja/SystemEvents";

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
          render: (row) => <span className="tabular-nums">{formatDateTime(row.ts)}</span>,
        },
        {
          key: "actor",
          header: t("auditoria.columns.actor"),
          render: (row) => {
            const actor = actorView(row.actor, t);
            const rawId = row.actor.startsWith("agent:") ? row.actor.slice("agent:".length) : row.actor;
            return (
              <span className="flex flex-wrap items-baseline gap-1.5" title={row.actor}>
                <span className="truncate">{actor.label}</span>
                {actor.id ? <ShortId value={rawId} /> : null}
              </span>
            );
          },
        },
        {
          key: "event",
          header: t("auditoria.columns.event"),
          render: (row) => {
            const label = eventLabel(row);
            return (
              <span className="flex flex-wrap items-baseline gap-1.5">
                <span className="truncate">{t(`events.${label.key}`)}</span>
                <code className="font-mono text-[11px] text-text-subtle">{row.event}</code>
              </span>
            );
          },
        },
        {
          key: "subject",
          header: t("auditoria.columns.subject"),
          render: (row) => (
            <span
              className="flex flex-wrap items-baseline gap-1.5"
              title={`${row.subject_type} · ${row.subject_id}`}
            >
              <span>{subjectTypeLabel(row.subject_type, t)}</span>
              <ShortId value={row.subject_id} />
            </span>
          ),
        },
        {
          key: "hash",
          header: t("auditoria.columns.hash"),
          render: (row) => <ShortId value={row.hash} kind="hash" />,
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
