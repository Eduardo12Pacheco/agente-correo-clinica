import { useState } from "react";

import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Dialog } from "@/components/Dialog";
import { Input } from "@/components/Input";
import { useT } from "@/i18n/useT";
import { useErasePatient } from "@/features/ajustes/hooks";

export function DataCard({
  isAdmin,
  onToast,
}: {
  isAdmin: boolean;
  onToast: (message: string) => void;
}) {
  const t = useT();
  const erase = useErasePatient();
  const [open, setOpen] = useState(false);
  const [patientId, setPatientId] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState<string | null>(null);
  const valid =
    patientId.trim() !== "" &&
    confirmation.trim() === patientId.trim() &&
    !erase.isPending;

  async function submit() {
    const id = patientId.trim();
    setError(null);
    try {
      await erase.mutateAsync(id);
      setOpen(false);
      setPatientId("");
      setConfirmation("");
      onToast(t("ajustes.data.done"));
    } catch {
      setError(t("ajustes.data.error"));
    }
  }

  return (
    <Card title={t("ajustes.data.title")}>
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-1">
          <h3 className="text-h3 text-text">{t("ajustes.data.seedTitle")}</h3>
          <p className="text-small text-text-muted">{t("ajustes.data.seedText")}</p>
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="text-h3 text-text">{t("ajustes.data.eraseTitle")}</h3>
          <p className="text-small text-text-muted">{t("ajustes.data.eraseHint")}</p>
          {isAdmin ? (
            <div>
              <Button
                variant="danger"
                size="sm"
                onClick={() => {
                  setOpen(true);
                  setError(null);
                }}
              >
                {t("ajustes.data.eraseButton")}
              </Button>
            </div>
          ) : (
            <p className="text-caption text-text-muted">{t("ajustes.data.adminOnly")}</p>
          )}
        </div>
      </div>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={t("ajustes.data.dialogTitle")}
        description={t("ajustes.data.dialogText")}
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setOpen(false)}>
              {t("ajustes.data.cancel")}
            </Button>
            <Button
              variant="danger"
              size="sm"
              disabled={!valid}
              loading={erase.isPending}
              onClick={() => void submit()}
            >
              {t("ajustes.data.confirm")}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <Input
            label={t("ajustes.data.patientId")}
            value={patientId}
            onChange={(event) => setPatientId(event.target.value)}
          />
          <Input
            label={t("ajustes.data.confirmLabel", { id: patientId || "P0001" })}
            helper={t("ajustes.data.dialogText")}
            value={confirmation}
            error={
              confirmation && confirmation !== patientId ? t("ajustes.data.mismatch") : undefined
            }
            onChange={(event) => setConfirmation(event.target.value)}
          />
          {error ? (
            <p role="alert" className="text-small text-danger">
              {error}
            </p>
          ) : null}
        </div>
      </Dialog>
    </Card>
  );
}
