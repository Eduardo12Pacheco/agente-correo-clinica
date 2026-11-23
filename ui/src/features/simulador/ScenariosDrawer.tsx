import { useState } from "react";

import type { Scenario } from "@/api/types";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Drawer } from "@/components/Drawer";
import { Input } from "@/components/Input";
import { useT } from "@/i18n/useT";
import { SCENARIO_PLAYLISTS } from "@/features/simulador/hooks";

export interface ScenariosDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  scenarios: Scenario[];
  sending: boolean;
  onSend: (id: string) => void;
  onPlay: (ids: string[]) => void;
}

export function ScenariosDrawer({
  open,
  onOpenChange,
  scenarios,
  sending,
  onSend,
  onPlay,
}: ScenariosDrawerProps) {
  const t = useT();
  const [query, setQuery] = useState("");

  const term = query.trim().toLowerCase();
  const filtered = term
    ? scenarios.filter(
        (scenario) =>
          scenario.id.toLowerCase().includes(term) ||
          scenario.title.toLowerCase().includes(term),
      )
    : scenarios;
  const categories = Array.from(new Set(filtered.map((scenario) => scenario.category)));

  return (
    <Drawer open={open} onOpenChange={onOpenChange} title={t("simulador.scenariosTitle")}>
      <div className="flex flex-col gap-4">
        <Input
          type="search"
          label={t("simulador.scenariosSearch")}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {filtered.length === 0 ? (
          <p className="text-small text-text-muted">{t("simulador.scenariosEmpty")}</p>
        ) : (
          categories.map((category) => (
            <details key={category} open className="rounded-[6px] border border-border">
              <summary className="cursor-pointer px-3 py-2 text-small font-medium text-text">
                {t(`simulador.categories.${category as "request"}`)}
                <span className="ml-2 text-caption text-text-muted">
                  {filtered.filter((scenario) => scenario.category === category).length}
                </span>
              </summary>
              <ul className="flex flex-col divide-y divide-border border-t border-border">
                {filtered
                  .filter((scenario) => scenario.category === category)
                  .map((scenario) => {
                    const playlist = SCENARIO_PLAYLISTS[scenario.id];
                    return (
                      <li
                        key={scenario.id}
                        data-testid={`scenario-${scenario.id}`}
                        className="flex items-start gap-3 px-3 py-2"
                      >
                        <div className="flex min-w-0 flex-1 flex-col gap-1">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-caption text-text-muted">
                              {scenario.id}
                            </span>
                            <span className="min-w-0 truncate text-small text-text">
                              {scenario.title}
                            </span>
                            {scenario.adversarial ? (
                              <Badge variant="danger">{t("simulador.adversarial")}</Badge>
                            ) : null}
                          </div>
                          <div className="flex flex-wrap gap-1">
                            <Badge variant="neutral">{scenario.outcome}</Badge>
                            {scenario.intent ? (
                              <Badge variant="info">
                                {t(`intents.${scenario.intent as "otro"}`)}
                              </Badge>
                            ) : null}
                            <Badge variant="neutral">{scenario.language.toUpperCase()}</Badge>
                          </div>
                        </div>
                        {playlist ? (
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={sending}
                            onClick={() => onPlay(playlist)}
                          >
                            {t("simulador.scenariosPlay")}
                          </Button>
                        ) : (
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={sending}
                            onClick={() => onSend(scenario.id)}
                          >
                            {t("simulador.scenariosSend")}
                          </Button>
                        )}
                      </li>
                    );
                  })}
              </ul>
            </details>
          ))
        )}
      </div>
    </Drawer>
  );
}
