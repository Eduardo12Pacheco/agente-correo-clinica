import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import type { SimulatorEmailPayload, SimulatorMessage } from "@/api/types";
import { PaneHeader } from "@/components/PaneHeader";
import { useNow } from "@/hooks/useNow";
import { useT } from "@/i18n/useT";
import { ComposeDialog } from "@/features/simulador/ComposeDialog";
import { MailList } from "@/features/simulador/MailList";
import type { SimulatorFolder } from "@/features/simulador/MailList";
import { PersonaSelect } from "@/features/simulador/PersonaSelect";
import { PipelinePanel } from "@/features/simulador/PipelinePanel";
import { ReadingPane } from "@/features/simulador/ReadingPane";
import { ScenariosDrawer } from "@/features/simulador/ScenariosDrawer";
import {
  useMailbox,
  usePersonas,
  useScenarios,
  useSimulatorSender,
} from "@/features/simulador/hooks";

export function SimuladorPage() {
  const t = useT();
  const navigate = useNavigate();
  const now = useNow();
  const personas = usePersonas();
  const [address, setAddress] = useState("");
  const [folder, setFolder] = useState<SimulatorFolder>("INBOX");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [composeOpen, setComposeOpen] = useState(false);
  const [replyTo, setReplyTo] = useState<SimulatorMessage | null>(null);
  const [scenariosOpen, setScenariosOpen] = useState(false);
  const [runId, setRunId] = useState<string | null>(null);
  const [lastMessageId, setLastMessageId] = useState<string | null>(null);
  const [sentCopies, setSentCopies] = useState<SimulatorMessage[]>([]);

  const patients = useMemo(() => personas.data?.items ?? [], [personas.data]);
  const effectiveAddress = address || patients[0]?.email || "";

  const mailbox = useMailbox(effectiveAddress, folder);
  const scenarios = useScenarios(true);
  const sender = useSimulatorSender({
    onSent: (accepted, copy) => {
      setRunId(accepted.run_id);
      setLastMessageId(accepted.message_id);
      setSelectedId(accepted.message_id);
      setComposeOpen(false);
      setScenariosOpen(false);
      setReplyTo(null);
      if (copy) {
        setSentCopies((current) => [
          {
            id: `local-${accepted.message_id}`,
            direction: "out",
            kind: "auto",
            folder: "Enviados",
            uid: 0,
            from_addr: copy.to,
            to: ["citas@ceibo-dental.example"],
            subject: copy.subject,
            date: new Date().toISOString(),
            body_text: copy.body,
            message_id_header: `<${accepted.message_id}@paciente.example>`,
            in_reply_to: null,
            thread_id: null,
            status: "sent",
            attachments: [],
          },
          ...current,
        ]);
      }
    },
  });

  const items = useMemo(
    () => (folder === "Enviados" ? sentCopies : (mailbox.data?.items ?? [])),
    [folder, mailbox.data?.items, sentCopies],
  );
  const effectiveSelectedId =
    selectedId && items.some((item) => item.id === selectedId)
      ? selectedId
      : (items[0]?.id ?? null);
  const selected = items.find((item) => item.id === effectiveSelectedId);

  function openCompose(reply?: SimulatorMessage) {
    setReplyTo(reply ?? null);
    setComposeOpen(true);
  }

  function send(payload: SimulatorEmailPayload) {
    sender.sendCompose(payload);
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("simulador.title")}
        actions={[
          {
            key: "scenarios",
            label: t("simulador.scenarios"),
            onClick: () => setScenariosOpen(true),
            variant: "ghost",
          },
          {
            key: "compose",
            label: t("simulador.compose"),
            onClick: () => openCompose(),
            variant: "primary",
          },
        ]}
      />
      <div className="grid min-h-0 flex-1 grid-cols-[360px_minmax(0,1fr)_320px]">
        <aside className="flex min-h-0 min-w-0 flex-col border-r border-border">
          <div className="shrink-0 border-b border-border p-3">
            <PersonaSelect
              patients={patients}
              value={effectiveAddress}
              onChange={(next) => {
                setAddress(next);
                setSelectedId(null);
              }}
            />
          </div>
          <div className="min-h-0 flex-1">
            <MailList
              items={items}
              folder={folder}
              selectedId={effectiveSelectedId}
              onSelect={setSelectedId}
              onFolderChange={(next) => {
                setFolder(next);
                setSelectedId(null);
              }}
              onCompose={() => openCompose()}
              loading={mailbox.isLoading && folder === "INBOX"}
              error={mailbox.isError && folder === "INBOX"}
              onRetry={() => void mailbox.refetch()}
              now={now}
            />
          </div>
        </aside>
        <section className="flex min-h-0 min-w-0 flex-col">
          <ReadingPane message={selected} onReply={openCompose} />
        </section>
        <aside className="min-h-0 overflow-auto border-l border-border p-4 scrollbar-thin">
          <PipelinePanel
            runId={runId}
            messageId={selected?.id ?? lastMessageId}
            threadId={selected?.thread_id ?? null}
            onOpenInbox={() => navigate("/bandeja")}
            onOpenDraft={(draftId) => navigate(`/borradores/${draftId}`)}
          />
        </aside>
      </div>
      <ComposeDialog
        open={composeOpen}
        onOpenChange={setComposeOpen}
        patients={patients}
        from={effectiveAddress}
        replyTo={replyTo}
        sending={sender.sending}
        onSend={send}
      />
      <ScenariosDrawer
        open={scenariosOpen}
        onOpenChange={setScenariosOpen}
        scenarios={scenarios.data?.items ?? []}
        sending={sender.sending}
        onSend={(id) => sender.sendScenario(id)}
        onPlay={(ids) => sender.playScenario(ids)}
      />
    </div>
  );
}
