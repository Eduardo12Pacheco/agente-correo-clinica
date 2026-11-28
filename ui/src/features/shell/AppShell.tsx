import { useEffect, useState } from "react";
import { Outlet, useNavigate } from "react-router-dom";

import { useStatus } from "@/api/queries";
import { CommandPalette } from "@/components/CommandPalette";
import type { PaletteItem } from "@/components/CommandPalette";
import { ModelBanner } from "@/components/ModelBanner";
import { useSse } from "@/hooks/useSse";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { NavRail } from "@/features/shell/NavRail";
import { TopBar } from "@/features/shell/TopBar";

const ROUTES: Array<{ path: string; key: TranslationKey }> = [
  { path: "/bandeja", key: "nav.bandeja" },
  { path: "/borradores", key: "nav.borradores" },
  { path: "/simulador", key: "nav.simulador" },
  { path: "/pacientes", key: "nav.pacientes" },
  { path: "/auditoria", key: "nav.auditoria" },
  { path: "/trazas", key: "nav.trazas" },
  { path: "/evaluacion", key: "nav.evaluacion" },
  { path: "/ajustes", key: "nav.ajustes" },
];

export function AppShell() {
  const t = useT();
  const navigate = useNavigate();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const { data: status } = useStatus();
  useSse(true);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const items: PaletteItem[] = ROUTES.map((route) => ({
    key: route.path,
    label: t(route.key),
    hint: t("palette.navigate"),
    onSelect: () => navigate(route.path),
  }));

  return (
    <div className="flex h-full min-h-0 flex-col bg-bg">
      <TopBar onOpenPalette={() => setPaletteOpen(true)} />
      <div className="flex min-h-0 flex-1">
        <NavRail />
        <div className="flex min-w-0 flex-1 flex-col">
          {status && !status.model.ok ? (
            <div className="px-4 pt-3">
              <ModelBanner detail={status.model.detail} />
            </div>
          ) : null}
          <main className="min-h-0 flex-1 overflow-hidden">
            <Outlet />
          </main>
        </div>
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} items={items} />
    </div>
  );
}
