import { useState } from "react";

import type { Citation, ThreadDetail } from "@/api/types";
import { useMe } from "@/api/queries";
import { PaneHeader } from "@/components/PaneHeader";
import { Tabs } from "@/components/Tabs";
import { useT } from "@/i18n/useT";
import { AgentTab } from "@/features/bandeja/AgentTab";
import { CitationDrawer } from "@/features/bandeja/CitationDrawer";
import { PatientTab } from "@/features/bandeja/PatientTab";
import { TicketTab } from "@/features/bandeja/TicketTab";
import { usePendingDraft } from "@/features/bandeja/hooks";

export interface ContextPaneProps {
  detail: ThreadDetail;
  now: Date;
  onClose?: () => void;
}

export function ContextPane({ detail, now, onClose }: ContextPaneProps) {
  const t = useT();
  const { data: me } = useMe();
  const pending = usePendingDraft(detail.thread.id);
  const [citation, setCitation] = useState<Citation | null>(null);
  const citations = pending.detail.data?.citations ?? [];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("context.title")}
        actions={
          onClose
            ? [{ key: "close", label: t("common.close"), onClick: onClose, variant: "ghost" }]
            : []
        }
      />
      <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">
        <Tabs
          defaultValue="agent"
          items={[
            {
              value: "patient",
              label: t("context.tabs.patient"),
              content: <PatientTab patientId={detail.thread.patient_id} role={me?.role} />,
            },
            {
              value: "agent",
              label: t("context.tabs.agent"),
              content: (
                <AgentTab
                  analysis={detail.analysis}
                  events={detail.events}
                  citations={citations}
                  onOpenCitation={setCitation}
                />
              ),
            },
            {
              value: "ticket",
              label: t("context.tabs.ticket"),
              content: <TicketTab ticket={detail.ticket} now={now} />,
            },
          ]}
        />
      </div>
      <CitationDrawer
        citation={citation}
        onOpenChange={(open) => {
          if (!open) {
            setCitation(null);
          }
        }}
      />
    </div>
  );
}
