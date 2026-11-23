import { useState } from "react";

import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { useT } from "@/i18n/useT";

export interface ApproveDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  flagLabels: string[];
  actions: string[];
  pending: boolean;
  onConfirm: (acknowledged: boolean) => void;
}

export function ApproveDialog({
  open,
  onOpenChange,
  flagLabels,
  actions,
  pending,
  onConfirm,
}: ApproveDialogProps) {
  const t = useT();
  const [acknowledged, setAcknowledged] = useState(false);

  function change(next: boolean) {
    if (!next) {
      setAcknowledged(false);
    }
    onOpenChange(next);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={change}
      title={t("borradores.approveDialogTitle")}
      description={t("borradores.approveDialogText")}
      footer={
        <>
          <Button variant="secondary" onClick={() => change(false)}>
            {t("common.cancel")}
          </Button>
          <Button
            variant="primary"
            loading={pending}
            disabled={!acknowledged}
            onClick={() => onConfirm(acknowledged)}
          >
            {t("borradores.confirmApprove")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {flagLabels.length > 0 ? (
          <section className="flex flex-col gap-1">
            <h3 className="text-h3 text-text">{t("borradores.approveWarnings")}</h3>
            <ul className="list-disc pl-5 text-small text-text">
              {flagLabels.map((label) => (
                <li key={label}>{label}</li>
              ))}
            </ul>
          </section>
        ) : null}
        {actions.length > 0 ? (
          <section className="flex flex-col gap-1">
            <h3 className="text-h3 text-text">{t("borradores.approveActions")}</h3>
            <ul className="list-disc pl-5 text-small text-text">
              {actions.map((label) => (
                <li key={label}>{label}</li>
              ))}
            </ul>
          </section>
        ) : null}
        <label className="flex items-start gap-2 text-small text-text">
          <input
            type="checkbox"
            checked={acknowledged}
            onChange={(event) => setAcknowledged(event.target.checked)}
            className="mt-0.5 h-4 w-4 rounded-[4px] border-border accent-[var(--accent)]"
          />
          {t("borradores.approveCheckbox")}
        </label>
      </div>
    </Dialog>
  );
}
