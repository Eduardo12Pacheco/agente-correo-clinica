import { useStatus } from "@/api/queries";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { ErrorBanner } from "@/components/ErrorBanner";
import { KeyValue } from "@/components/KeyValue";
import { Skeleton } from "@/components/Skeleton";
import { useT } from "@/i18n/useT";

export function ModelCard() {
  const t = useT();
  const status = useStatus();
  const model = status.data?.model;

  return (
    <Card title={t("ajustes.model.title")}>
      {status.isLoading ? (
        <Skeleton lines={4} />
      ) : status.isError || !model ? (
        <ErrorBanner
          title={t("ajustes.model.loadError")}
          onRetry={() => void status.refetch()}
        />
      ) : (
        <div className="flex flex-col gap-4">
          <KeyValue
            items={[
              { key: "provider", label: t("ajustes.model.provider"), value: model.provider },
              { key: "model", label: t("ajustes.model.model"), value: model.model, mono: true },
              {
                key: "status",
                label: t("ajustes.model.status"),
                value: (
                  <Badge variant={model.ok ? "success" : "danger"}>
                    {model.ok ? t("ajustes.model.online") : t("ajustes.model.offline")}
                  </Badge>
                ),
              },
            ]}
          />
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              loading={status.isFetching}
              onClick={() => void status.refetch()}
            >
              {status.isFetching ? t("ajustes.model.testing") : t("ajustes.model.test")}
            </Button>
            {model.detail ? (
              <span className="text-caption text-text-muted">{model.detail}</span>
            ) : null}
          </div>
          <p className="text-caption text-text-muted">{t("ajustes.model.note")}</p>
        </div>
      )}
    </Card>
  );
}
