import { useState } from "react";

import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { Switch } from "@/components/Switch";
import { Textarea } from "@/components/Textarea";
import { useT } from "@/i18n/useT";

const MIN_REASON = 5;

export interface RejectDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  pending: boolean;
  onConfirm: (reason: string, handoff: boolean) => void;
}

export function RejectDialog({ open, onOpenChange, pending, onConfirm }: RejectDialogProps) {
  const t = useT();
  const [reason, setReason] = useState("");
  const [handoff, setHandoff] = useState(true);
  const valid = reason.trim().length >= MIN_REASON;

  function change(next: boolean) {
    onOpenChange(next);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={change}
      title={t("borradores.rejectDialogTitle")}
      footer={
        <>
          <Button variant="secondary" onClick={() => change(false)}>
            {t("common.cancel")}
          </Button>
          <Button
            variant="danger"
            loading={pending}
            disabled={!valid}
            onClick={() => onConfirm(reason.trim(), handoff)}
          >
            {t("borradores.rejectConfirm")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <Textarea
          label={t("borradores.rejectReason")}
          helper={t("borradores.rejectReasonHelper")}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          rows={4}
        />
        <Switch
          checked={handoff}
          onCheckedChange={setHandoff}
          label={t("borradores.rejectHandoff")}
          description={t("borradores.rejectHandoffText")}
        />
      </div>
    </Dialog>
  );
}
