import { useState } from "react";

import type { AccountTest, MailAccount, MailAccountUpdate } from "@/api/types";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Drawer } from "@/components/Drawer";
import { Input } from "@/components/Input";
import { Select } from "@/components/Select";
import { Switch } from "@/components/Switch";
import { useT } from "@/i18n/useT";
import {
  useSetAccountSecret,
  useTestAccount,
  useUpdateAccount,
} from "@/features/ajustes/hooks";

const LOOPBACK = new Set(["127.0.0.1", "::1", "localhost"]);

function isLoopback(host: string | null): boolean {
  return host !== null && LOOPBACK.has(host.toLowerCase());
}

export function AccountDrawer({
  account,
  onClose,
  onSaved,
}: {
  account: MailAccount | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const t = useT();
  const update = useUpdateAccount();
  const saveSecret = useSetAccountSecret();
  const test = useTestAccount();
  const [form, setForm] = useState<MailAccountUpdate>(() =>
    account
      ? {
          name: account.name,
          enabled: account.enabled,
          auto_send_enabled: account.auto_send_enabled,
          imap_host: account.imap_host ?? "",
          imap_port: account.imap_port ?? undefined,
          imap_security: (account.imap_security ?? "ssl") as "ssl" | "starttls" | "none",
          smtp_host: account.smtp_host ?? "",
          smtp_port: account.smtp_port ?? undefined,
          smtp_security: (account.smtp_security ?? "ssl") as "ssl" | "starttls" | "none",
          username: account.username ?? "",
          auth_mode: account.auth_mode as "password" | "xoauth2",
          verify_certs: account.verify_certs,
        }
      : {},
  );
  const [secret, setSecretValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AccountTest | null>(null);

  if (!account) {
    return null;
  }

  const simulator = account.kind === "simulator";
  const remote = !simulator && !isLoopback(account.imap_host);
  const identityLocked = remote && form.verify_certs === false;

  async function save() {
    if (!account) {
      return;
    }
    setError(null);
    try {
      const changes: MailAccountUpdate = { ...form };
      if (simulator) {
        delete changes.imap_host;
        delete changes.imap_port;
        delete changes.imap_security;
        delete changes.smtp_host;
        delete changes.smtp_port;
        delete changes.smtp_security;
        delete changes.username;
        delete changes.auth_mode;
        delete changes.verify_certs;
      }
      await update.mutateAsync({ id: account.id, changes });
      if (secret) {
        try {
          await saveSecret.mutateAsync({ id: account.id, secret });
        } catch {
          setSecretValue("");
          setError(t("ajustes.accounts.passwordUnavailable"));
          return;
        }
        setSecretValue("");
      }
      onSaved(t("ajustes.accounts.saved"));
      onClose();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : t("ajustes.accounts.saveError"));
    }
  }

  async function runTest() {
    if (!account) {
      return;
    }
    setResult(null);
    try {
      setResult(await test.mutateAsync(account.id));
    } catch (exc) {
      setResult({
        ok: false,
        mode: account.kind,
        detail: exc instanceof Error ? exc.message : t("ajustes.accounts.testFail", { detail: "" }),
        capabilities: {},
        sender: false,
      });
    }
  }

  return (
    <Drawer
      open={account !== null}
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
      title={t("ajustes.accounts.drawerTitle", { name: account.name })}
      footer={
        <>
          <Button variant="secondary" size="sm" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            variant="primary"
            size="sm"
            loading={update.isPending || saveSecret.isPending}
            disabled={identityLocked}
            onClick={() => void save()}
          >
            {t("ajustes.accounts.save")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <Input
          label={t("ajustes.accounts.fields.name")}
          value={String(form.name ?? "")}
          onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
        />
        <div className="flex flex-col gap-3 rounded-[6px] border border-border p-3">
          <Switch
            checked={Boolean(form.enabled)}
            onCheckedChange={(checked) =>
              setForm((current) => ({ ...current, enabled: checked }))
            }
            label={t("ajustes.accounts.enabled")}
          />
          <Switch
            checked={Boolean(form.auto_send_enabled)}
            onCheckedChange={(checked) =>
              setForm((current) => ({ ...current, auto_send_enabled: checked }))
            }
            label={t("ajustes.accounts.columns.autoSend")}
          />
        </div>
        {!simulator ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                label={t("ajustes.accounts.fields.imapHost")}
                value={String(form.imap_host ?? "")}
                onChange={(event) =>
                  setForm((current) => ({ ...current, imap_host: event.target.value }))
                }
              />
              <Input
                type="number"
                label={t("ajustes.accounts.fields.imapPort")}
                value={form.imap_port ?? ""}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    imap_port: Number(event.target.value) || undefined,
                  }))
                }
              />
              <Select
                label={t("ajustes.accounts.fields.imapSecurity")}
                value={form.imap_security}
                onValueChange={(value) =>
                  setForm((current) => ({
                    ...current,
                    imap_security: value as "ssl" | "starttls" | "none",
                  }))
                }
                items={[
                  { value: "ssl", label: t("ajustes.accounts.security.ssl") },
                  { value: "starttls", label: t("ajustes.accounts.security.starttls") },
                  { value: "none", label: t("ajustes.accounts.security.none") },
                ]}
              />
              <Input
                label={t("ajustes.accounts.fields.smtpHost")}
                value={String(form.smtp_host ?? "")}
                onChange={(event) =>
                  setForm((current) => ({ ...current, smtp_host: event.target.value }))
                }
              />
              <Input
                type="number"
                label={t("ajustes.accounts.fields.smtpPort")}
                value={form.smtp_port ?? ""}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    smtp_port: Number(event.target.value) || undefined,
                  }))
                }
              />
              <Select
                label={t("ajustes.accounts.fields.smtpSecurity")}
                value={form.smtp_security}
                onValueChange={(value) =>
                  setForm((current) => ({
                    ...current,
                    smtp_security: value as "ssl" | "starttls" | "none",
                  }))
                }
                items={[
                  { value: "ssl", label: t("ajustes.accounts.security.ssl") },
                  { value: "starttls", label: t("ajustes.accounts.security.starttls") },
                  { value: "none", label: t("ajustes.accounts.security.none") },
                ]}
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                label={t("ajustes.accounts.fields.username")}
                value={String(form.username ?? "")}
                onChange={(event) =>
                  setForm((current) => ({ ...current, username: event.target.value }))
                }
              />
              <Select
                label={t("ajustes.accounts.fields.authMode")}
                value={form.auth_mode}
                onValueChange={(value) =>
                  setForm((current) => ({
                    ...current,
                    auth_mode: value as "password" | "xoauth2",
                  }))
                }
                items={[
                  { value: "password", label: t("ajustes.accounts.authModes.password") },
                  { value: "xoauth2", label: t("ajustes.accounts.authModes.xoauth2") },
                ]}
              />
            </div>
            <Input
              type="password"
              autoComplete="new-password"
              label={t("ajustes.accounts.fields.password")}
              helper={t("ajustes.accounts.passwordHint")}
              value={secret}
              onChange={(event) => setSecretValue(event.target.value)}
            />
            <Switch
              checked={Boolean(form.verify_certs)}
              disabled={remote}
              onCheckedChange={(checked) =>
                setForm((current) => ({ ...current, verify_certs: checked }))
              }
              label={t("ajustes.accounts.fields.verifyCerts")}
              description={t("ajustes.accounts.verifyCertsHint")}
            />
          </>
        ) : null}
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            loading={test.isPending}
            onClick={() => void runTest()}
          >
            {test.isPending ? t("ajustes.accounts.testing") : t("ajustes.accounts.test")}
          </Button>
        </div>
        {result ? (
          <div
            role="status"
            className="flex flex-col gap-2 rounded-[6px] border border-border bg-surface-2 p-3"
          >
            <p className="text-small text-text">
              {result.ok
                ? t("ajustes.accounts.testOk", { mode: result.mode })
                : t("ajustes.accounts.testFail", { detail: result.detail })}
            </p>
            {Object.keys(result.capabilities).length ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-caption text-text-muted">
                  {t("ajustes.accounts.capabilities")}
                </span>
                {Object.entries(result.capabilities).map(([name, enabled]) => (
                  <Badge key={name} variant={enabled ? "success" : "neutral"}>
                    {name.toUpperCase()}
                  </Badge>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="rounded-[6px] border border-danger/40 bg-danger-soft p-3 text-small text-danger-fg">
            {error}
          </p>
        ) : null}
      </div>
    </Drawer>
  );
}
