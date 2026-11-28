import type { AuditEvent } from "@/api/types";
import { Drawer } from "@/components/Drawer";
import { KeyValue } from "@/components/KeyValue";
import { ShortId } from "@/components/ShortId";
import { useT } from "@/i18n/useT";
import { formatDateTime } from "@/lib/format";
import { actorView, subjectTypeLabel } from "@/features/bandeja/labels";
import { eventLabel } from "@/features/bandeja/SystemEvents";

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
                value: formatDateTime(event.ts),
              },
              {
                key: "actor",
                label: t("auditoria.columns.actor"),
                value: (
                  <span className="flex flex-wrap items-baseline gap-1.5" title={event.actor}>
                    <span>{actorView(event.actor, t).label}</span>
                    {actorView(event.actor, t).id ? (
                      <ShortId
                        value={
                          event.actor.startsWith("agent:")
                            ? event.actor.slice("agent:".length)
                            : event.actor
                        }
                      />
                    ) : null}
                  </span>
                ),
              },
              {
                key: "event",
                label: t("auditoria.columns.event"),
                value: (
                  <span className="flex flex-wrap items-baseline gap-1.5">
                    <span>{t(`events.${eventLabel(event).key}`)}</span>
                    <code className="font-mono text-[11px] text-text-subtle">
                      {event.event}
                    </code>
                  </span>
                ),
              },
              {
                key: "subject",
                label: t("auditoria.columns.subject"),
                value: (
                  <span
                    className="flex flex-wrap items-baseline gap-1.5"
                    title={`${event.subject_type} · ${event.subject_id}`}
                  >
                    <span>{subjectTypeLabel(event.subject_type, t)}</span>
                    <ShortId value={event.subject_id} />
                  </span>
                ),
              },
              {
                key: "hash",
                label: t("auditoria.columns.hash"),
                value: <ShortId value={event.hash} kind="hash" />,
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
