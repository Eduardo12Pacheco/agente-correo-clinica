import { useStatus } from "@/api/queries";
import { Card } from "@/components/Card";
import { KeyValue } from "@/components/KeyValue";
import { useT } from "@/i18n/useT";

export function AboutCard() {
  const t = useT();
  const status = useStatus();

  return (
    <Card title={t("ajustes.about.title")}>
      <div className="flex flex-col gap-4">
        <KeyValue
          items={[
            {
              key: "version",
              label: t("ajustes.about.version"),
              value: status.data?.version ?? "—",
              mono: true,
            },
            {
              key: "license",
              label: t("ajustes.about.license"),
              value: t("ajustes.about.licenseValue"),
            },
            {
              key: "third-party",
              label: t("ajustes.about.thirdParty"),
              value: (
                <a
                  className="text-accent underline-offset-2 hover:underline focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
                  href="https://github.com/Eduardo12Pacheco/agente-correo-clinica/blob/main/docs/THIRD_PARTY.md"
                  target="_blank"
                  rel="noreferrer"
                >
                  {t("ajustes.about.thirdPartyPath")}
                </a>
              ),
            },
          ]}
        />
        <p className="text-caption text-text-muted">{t("footer.synthetic")}</p>
      </div>
    </Card>
  );
}
