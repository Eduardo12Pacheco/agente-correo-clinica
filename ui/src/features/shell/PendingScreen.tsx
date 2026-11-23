import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { EmptyState } from "@/components/EmptyState";
import { Card } from "@/components/Card";

const SCREENS: Record<string, TranslationKey> = {
  bandeja: "screens.bandeja",
  borradores: "screens.borradores",
  simulador: "screens.simulador",
  pacientes: "screens.pacientes",
  auditoria: "screens.auditoria",
  trazas: "screens.trazas",
  evaluacion: "screens.evaluacion",
  ajustes: "screens.ajustes",
};

export function PendingScreen({ screen }: { screen: keyof typeof SCREENS }) {
  const t = useT();
  const title = t(SCREENS[screen] ?? "states.pendingScreenTitle");
  return (
    <div className="h-full overflow-auto p-6 scrollbar-thin">
      <Card>
        <EmptyState
          title={t("states.pendingScreenTitle", { screen: title })}
          text={t("states.pendingScreenText")}
        />
      </Card>
    </div>
  );
}
