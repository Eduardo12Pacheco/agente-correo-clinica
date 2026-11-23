import { useState } from "react";
import type { FormEvent } from "react";

import type { PatientSummary, SimulatorEmailPayload, SimulatorMessage } from "@/api/types";
import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { Input } from "@/components/Input";
import { Select } from "@/components/Select";
import { Textarea } from "@/components/Textarea";
import { useT } from "@/i18n/useT";
import { replySubject } from "@/features/simulador/hooks";

export interface ComposeDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  patients: PatientSummary[];
  from: string;
  replyTo?: SimulatorMessage | null;
  sending: boolean;
  onSend: (payload: SimulatorEmailPayload) => void;
}

const FORM_ID = "simulator-compose-form";

function ComposeForm({
  patients,
  from,
  replyTo,
  onSend,
}: Omit<ComposeDialogProps, "open" | "onOpenChange" | "sending">) {
  const t = useT();
  const [sender, setSender] = useState(from);
  const [subject, setSubject] = useState(replyTo ? replySubject(replyTo.subject) : "");
  const [body, setBody] = useState("");
  const [attachment, setAttachment] = useState<"none" | "pdf" | "image">("none");
  const [errors, setErrors] = useState<{ subject?: string; body?: string }>({});

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextErrors: { subject?: string; body?: string } = {};
    if (!subject.trim()) {
      nextErrors.subject = t("simulador.subjectRequired");
    }
    if (!body.trim()) {
      nextErrors.body = t("simulador.messageRequired");
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      return;
    }
    const payload: SimulatorEmailPayload = {
      from: sender,
      subject: subject.trim(),
      body,
      attachment_sample: attachment,
    };
    if (replyTo?.message_id_header) {
      payload.in_reply_to = replyTo.message_id_header;
      payload.references = [replyTo.message_id_header];
    }
    onSend(payload);
  }

  return (
    <form id={FORM_ID} className="flex flex-col gap-3" onSubmit={submit}>
      <Select
        label={t("simulador.from")}
        value={sender}
        onValueChange={setSender}
        items={patients.map((patient) => ({
          value: patient.email,
          label: `${patient.full_name} · ${patient.id}`,
        }))}
      />
      <Input
        label={t("simulador.subject")}
        value={subject}
        error={errors.subject}
        onChange={(event) => setSubject(event.target.value)}
      />
      <Textarea
        label={t("simulador.message")}
        rows={8}
        value={body}
        error={errors.body}
        onChange={(event) => setBody(event.target.value)}
      />
      <Select
        label={t("simulador.attachmentSample")}
        value={attachment}
        onValueChange={(value) => setAttachment(value as "none" | "pdf" | "image")}
        items={[
          { value: "none", label: t("simulador.attachmentNone") },
          { value: "pdf", label: t("simulador.attachmentPdf") },
          { value: "image", label: t("simulador.attachmentImage") },
        ]}
      />
      <p className="text-caption text-text-muted">{t("simulador.composeHelper")}</p>
    </form>
  );
}

export function ComposeDialog({
  open,
  onOpenChange,
  patients,
  from,
  replyTo,
  sending,
  onSend,
}: ComposeDialogProps) {
  const t = useT();
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t("simulador.compose")}
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button variant="primary" type="submit" form={FORM_ID} loading={sending}>
            {t("simulador.send")}
          </Button>
        </>
      }
    >
      <ComposeForm
        key={`${from}-${replyTo?.id ?? "new"}-${open ? "open" : "closed"}`}
        patients={patients}
        from={from}
        replyTo={replyTo}
        onSend={onSend}
      />
    </Dialog>
  );
}
