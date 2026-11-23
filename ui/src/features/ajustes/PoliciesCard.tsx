import { Card } from "@/components/Card";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Skeleton } from "@/components/Skeleton";
import { Table } from "@/components/Table";
import { useT } from "@/i18n/useT";
import { usePolicy } from "@/features/ajustes/hooks";

export function PoliciesCard() {
  const t = useT();
  const policy = usePolicy();

  return (
    <Card title={t("ajustes.policies.title")}>
      {policy.isLoading ? (
        <Skeleton lines={8} />
      ) : policy.isError ? (
        <ErrorBanner
          title={t("ajustes.policies.loadError")}
          onRetry={() => void policy.refetch()}
        />
      ) : policy.data ? (
        <div className="flex flex-col gap-6">
          <div className="flex flex-col gap-2">
            <h3 className="text-h3 text-text">{t("ajustes.policies.rules")}</h3>
            <Table
              caption={t("ajustes.policies.rules")}
              columns={[
                { key: "id", header: t("ajustes.policies.columns.rule") },
                { key: "outcome", header: t("ajustes.policies.columns.outcome") },
                { key: "title", header: t("ajustes.policies.columns.title") },
              ]}
              rows={policy.data.rules}
              rowKey={(row) => row.id}
            />
          </div>
          <div className="flex flex-col gap-2">
            <h3 className="text-h3 text-text">{t("ajustes.policies.tools")}</h3>
            <Table
              caption={t("ajustes.policies.tools")}
              columns={[
                {
                  key: "name",
                  header: t("ajustes.policies.columns.tool"),
                  render: (row) => <span className="font-mono text-caption">{row.name}</span>,
                },
                { key: "risk", header: t("ajustes.policies.columns.risk") },
                { key: "approval", header: t("ajustes.policies.columns.approval") },
              ]}
              rows={policy.data.tools}
              rowKey={(row) => row.name}
            />
          </div>
        </div>
      ) : null}
    </Card>
  );
}
