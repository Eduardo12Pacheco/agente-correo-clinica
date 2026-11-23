import { useState } from "react";

import type { RuntimeSettings } from "@/api/types";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { Skeleton } from "@/components/Skeleton";
import { Switch } from "@/components/Switch";
import { useT } from "@/i18n/useT";
import { useSettings, useUpdateSettings } from "@/features/ajustes/hooks";

interface FormState {
  autosend_enabled: boolean;
  autosend_threshold: string;
  ack_enabled: boolean;
  poll_interval_s: string;
  sla_first_response_minutes: string;
  sla_emergency_minutes: string;
}

function toForm(settings: RuntimeSettings): FormState {
  return {
    autosend_enabled: settings.autosend_enabled,
    autosend_threshold: String(settings.autosend_threshold),
    ack_enabled: settings.ack_enabled,
    poll_interval_s: String(settings.poll_interval_s),
    sla_first_response_minutes: String(settings.sla_first_response_minutes),
    sla_emergency_minutes: String(settings.sla_emergency_minutes),
  };
}

export function AutoSendSlaCard({
  isAdmin,
  onSaved,
}: {
  isAdmin: boolean;
  onSaved: (message: string) => void;
}) {
  const t = useT();
  const settings = useSettings();
  const saveSettings = useUpdateSettings();
  const [edits, setEdits] = useState<Partial<FormState>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  const form: FormState | null = settings.data
    ? { ...toForm(settings.data), ...edits }
    : null;

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setEdits((current) => ({ ...current, [key]: value }));
  }

  function validate(current: FormState): Record<string, string> {
    const next: Record<string, string> = {};
    const threshold = Number(current.autosend_threshold);
    if (!Number.isFinite(threshold) || threshold < 0.5 || threshold > 1) {
      next.threshold = t("ajustes.autosend.thresholdError");
    }
    const first = Number(current.sla_first_response_minutes);
    if (!Number.isInteger(first) || first < 15) {
      next.first = t("ajustes.autosend.firstResponseError");
    }
    const emergency = Number(current.sla_emergency_minutes);
    if (!Number.isInteger(emergency) || emergency < 1) {
      next.emergency = t("ajustes.autosend.emergencyError");
    }
    const poll = Number(current.poll_interval_s);
    if (!Number.isInteger(poll) || poll < 1) {
      next.poll = t("ajustes.autosend.numberError");
    }
    return next;
  }

  async function save() {
    if (!form) {
      return;
    }
    const nextErrors = validate(form);
    setErrors(nextErrors);
    setSaved(false);
    if (Object.keys(nextErrors).length > 0) {
      return;
    }
    try {
      await saveSettings.mutateAsync({
        autosend_enabled: form.autosend_enabled,
        autosend_threshold: Number(form.autosend_threshold),
        ack_enabled: form.ack_enabled,
        poll_interval_s: Number(form.poll_interval_s),
        sla_first_response_minutes: Number(form.sla_first_response_minutes),
        sla_emergency_minutes: Number(form.sla_emergency_minutes),
      });
      setSaved(true);
      setEdits({});
      onSaved(t("ajustes.autosend.saved"));
    } catch {
      setSaved(false);
    }
  }

  return (
    <Card title={t("ajustes.autosend.title")}>
      {settings.isError ? (
        <ErrorBanner
          title={t("ajustes.autosend.loadError")}
          onRetry={() => void settings.refetch()}
        />
      ) : settings.isLoading || !form ? (
        <Skeleton lines={6} />
      ) : (
        <form
          noValidate
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <fieldset disabled={!isAdmin} className="flex flex-col gap-4 disabled:opacity-70">
            <Switch
              checked={form.autosend_enabled}
              onCheckedChange={(checked) => update("autosend_enabled", checked)}
              label={t("ajustes.autosend.enabled")}
              description={t("ajustes.autosend.enabledHint")}
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                type="number"
                step="0.01"
                min="0.5"
                max="1"
                label={t("ajustes.autosend.threshold")}
                helper={t("ajustes.autosend.thresholdHint")}
                error={errors.threshold}
                value={form.autosend_threshold}
                onChange={(event) => update("autosend_threshold", event.target.value)}
              />
              <Input
                type="number"
                min="1"
                label={t("ajustes.autosend.pollInterval")}
                error={errors.poll}
                value={form.poll_interval_s}
                onChange={(event) => update("poll_interval_s", event.target.value)}
              />
              <Input
                type="number"
                min="15"
                label={t("ajustes.autosend.slaFirst")}
                error={errors.first}
                value={form.sla_first_response_minutes}
                onChange={(event) =>
                  update("sla_first_response_minutes", event.target.value)
                }
              />
              <Input
                type="number"
                min="1"
                label={t("ajustes.autosend.slaEmergency")}
                error={errors.emergency}
                value={form.sla_emergency_minutes}
                onChange={(event) => update("sla_emergency_minutes", event.target.value)}
              />
            </div>
            <Switch
              checked={form.ack_enabled}
              onCheckedChange={(checked) => update("ack_enabled", checked)}
              label={t("ajustes.autosend.ack")}
              description={t("ajustes.autosend.ackHint")}
            />
          </fieldset>
          {!isAdmin ? <p className="text-caption text-text-muted">{t("ajustes.adminOnly")}</p> : null}
          {saveSettings.isError ? (
            <ErrorBanner title={t("ajustes.autosend.saveError")} />
          ) : null}
          {saved ? (
            <p role="status" className="text-small text-success-fg">
              {t("ajustes.autosend.saved")}
            </p>
          ) : null}
          {isAdmin ? (
            <div>
              <Button type="submit" variant="primary" size="sm" loading={saveSettings.isPending}>
                {t("ajustes.autosend.save")}
              </Button>
            </div>
          ) : null}
        </form>
      )}
    </Card>
  );
}
