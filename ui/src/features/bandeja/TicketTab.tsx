import { Ticket as TicketIcon } from "lucide-react";

import type { Ticket } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { KeyValue } from "@/components/KeyValue";
import { SlaChip } from "@/components/SlaChip";
import { useT } from "@/i18n/useT";
import { formatDateTime } from "@/lib/format";

export function TicketTab({ ticket, now }: { ticket: Ticket | null; now: Date }) {
  const t = useT();
  if (!ticket) {
    return (
      <EmptyState
        icon={<TicketIcon size={48} strokeWidth={1.25} />}
        title={t("context.ticketEmpty")}
        text={t("context.ticketEmptyText")}
      />
    );
  }
  return (
    <div data-testid="ticket-tab" className="flex flex-col gap-3">
      <KeyValue
        items={[
          {
            key: "number",
            label: t("context.ticketNumber"),
            value: ticket.number,
            mono: true,
          },
          {
            key: "kind",
            label: t("context.ticketKind"),
            value: t(`context.ticketKinds.${ticket.kind as "general"}`),
          },
          {
            key: "priority",
            label: t("context.ticketPriority"),
            value: t(`context.priorities.${ticket.priority as "normal"}`),
          },
          {
            key: "status",
            label: t("context.ticketStatus"),
            value: t(`context.ticketStatuses.${ticket.status as "open"}`),
          },
          {
            key: "first",
            label: t("context.ticketFirstResponse"),
            value: ticket.first_response_at
              ? formatDateTime(ticket.first_response_at)
              : t("context.notAvailable"),
          },
        ]}
      />
      <SlaChip state={ticket.sla_state} dueAt={ticket.sla_due_at} now={now} />
    </div>
  );
}
