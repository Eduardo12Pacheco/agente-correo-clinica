import { Pencil, Server } from "lucide-react";

import type { MailAccount } from "@/api/types";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Skeleton } from "@/components/Skeleton";
import { Table } from "@/components/Table";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { useAccounts } from "@/features/ajustes/hooks";

export function AccountsCard({
  isAdmin,
  onEdit,
}: {
  isAdmin: boolean;
  onEdit: (account: MailAccount) => void;
}) {
  const t = useT();
  const accounts = useAccounts(isAdmin);
  const rows = accounts.data?.items ?? [];

  return (
    <Card title={t("ajustes.accounts.title")}>
      <div className="flex flex-col gap-3">
        <p className="text-small text-text-muted">{t("ajustes.accounts.hint")}</p>
        {!isAdmin ? (
          <p className="rounded-[6px] border border-border bg-surface-2 p-3 text-small text-text-muted">
            {t("ajustes.adminOnly")}
          </p>
        ) : accounts.isLoading ? (
          <Skeleton lines={4} />
        ) : accounts.isError ? (
          <ErrorBanner
            title={t("ajustes.accounts.loadError")}
            onRetry={() => void accounts.refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<Server size={48} strokeWidth={1.25} />}
            title={t("ajustes.accounts.emptyTitle")}
            text={t("ajustes.accounts.emptyText")}
          />
        ) : (
          <Table
            caption={t("ajustes.accounts.title")}
            columns={[
              {
                key: "name",
                header: t("ajustes.accounts.columns.name"),
                render: (row) => (
                  <div className="flex flex-col">
                    <span className="text-text">{row.name}</span>
                    <span className="font-mono text-caption text-text-muted">{row.id}</span>
                  </div>
                ),
              },
              {
                key: "kind",
                header: t("ajustes.accounts.columns.kind"),
                render: (row) => (
                  <Badge variant="neutral">
                    {t(`ajustes.accounts.kinds.${row.kind}` as TranslationKey)}
                  </Badge>
                ),
              },
              {
                key: "status",
                header: t("ajustes.accounts.columns.status"),
                render: (row) => (
                  <Badge variant={row.enabled ? "success" : "neutral"}>
                    {row.enabled
                      ? t("ajustes.accounts.enabled")
                      : t("ajustes.accounts.disabled")}
                  </Badge>
                ),
              },
              {
                key: "auto",
                header: t("ajustes.accounts.columns.autoSend"),
                render: (row) => (
                  <Badge variant={row.auto_send_enabled ? "success" : "neutral"}>
                    {row.auto_send_enabled
                      ? t("ajustes.accounts.autoSendOn")
                      : t("ajustes.accounts.autoSendOff")}
                  </Badge>
                ),
              },
              {
                key: "actions",
                header: t("common.actions"),
                render: (row) => (
                  <Button
                    variant="ghost"
                    size="sm"
                    leadingIcon={<Pencil size={14} strokeWidth={1.5} aria-hidden />}
                    onClick={() => onEdit(row)}
                  >
                    {t("ajustes.accounts.edit")}
                  </Button>
                ),
              },
            ]}
            rows={rows}
            rowKey={(row) => row.id}
          />
        )}
        <p className="text-caption text-text-muted">{t("ajustes.accounts.realNote")}</p>
      </div>
    </Card>
  );
}
