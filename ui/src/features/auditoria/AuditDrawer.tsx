import type { AuditEvent } from "@/api/types";
import { Drawer } from "@/components/Drawer";
import { KeyValue } from "@/components/KeyValue";
import { useT } from "@/i18n/useT";
import { formatAuditMoment } from "@/features/auditoria/format";

export function AuditDrawer({
  event,
  onClose,
}: {
  event: AuditEvent | null;
  onClose: () => void;
}) {
  const t = useT();
  return (
    <Drawer
      open={event !== null}
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
      title={event ? t("auditoria.detailsTitle", { seq: event.seq }) : ""}
    >
      {event ? (
        <div className="flex flex-col gap-4">
          <KeyValue
            items={[
              {
                key: "time",
                label: t("auditoria.columns.time"),
                value: formatAuditMoment(event.ts),
              },
              { key: "actor", label: t("auditoria.columns.actor"), value: event.actor },
              {
                key: "event",
                label: t("auditoria.columns.event"),
                value: event.event,
                mono: true,
              },
              {
                key: "subject",
                label: t("auditoria.columns.subject"),
                value: `${event.subject_type} · ${event.subject_id}`,
              },
              {
                key: "hash",
                label: t("auditoria.columns.hash"),
                value: event.hash,
                mono: true,
              },
            ]}
          />
          <div className="flex flex-col gap-2">
            <h3 className="text-h3 text-text">{t("auditoria.detailsPayload")}</h3>
            <p className="text-caption text-text-muted">{t("auditoria.detailsRedacted")}</p>
            <pre tabIndex={0} className="max-h-[420px] overflow-auto rounded-[6px] border border-border bg-surface-2 p-3 font-mono text-caption text-text scrollbar-thin">
              {JSON.stringify(event.payload, null, 2)}
            </pre>
          </div>
        </div>
      ) : null}
    </Drawer>
  );
}
