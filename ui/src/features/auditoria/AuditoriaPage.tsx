import { Download, ScrollText } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import type { AuditChain, AuditEvent } from "@/api/types";
import { useMe } from "@/api/queries";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { PaneHeader } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { useT } from "@/i18n/useT";
import { AuditDrawer } from "@/features/auditoria/AuditDrawer";
import { AuditTable } from "@/features/auditoria/AuditTable";
import { ChainCard } from "@/features/auditoria/ChainCard";
import {
  auditExportHref,
  useAudit,
  useVerifyAudit,
} from "@/features/auditoria/hooks";
import type { AuditFilters } from "@/features/auditoria/hooks";

const EMPTY: AuditFilters = {};

export function AuditoriaPage() {
  const t = useT();
  const me = useMe();
  const isAdmin = me.data?.role === "admin";
  const [params] = useSearchParams();
  const eventParam = params.get("event") ?? "";
  const seqParam = params.get("seq");
  const [draft, setDraft] = useState<AuditFilters>(
    eventParam ? { event: eventParam } : EMPTY,
  );
  const [filters, setFilters] = useState<AuditFilters>(
    eventParam ? { event: eventParam } : EMPTY,
  );
  const [selected, setSelected] = useState<AuditEvent | null>(null);
  const [closedSeq, setClosedSeq] = useState<string | null>(null);
  const audit = useAudit(filters);
  const verify = useVerifyAudit();

  const chain: AuditChain = audit.data?.chain ?? {
    intact: true,
    events: 0,
    first_bad_seq: null,
  };

  function update(key: keyof AuditFilters, value: string) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  function apply() {
    const normalised: AuditFilters = {};
    for (const [key, value] of Object.entries(draft)) {
      if (value) {
        if (key === "from") {
          normalised.from = `${value}T00:00:00`;
        } else if (key === "to") {
          normalised.to = `${value}T23:59:59`;
        } else {
          normalised[key as keyof AuditFilters] = value;
        }
      }
    }
    setFilters(normalised);
  }

  const rows = audit.data?.items ?? [];
  const linkedEvent =
    seqParam && closedSeq !== seqParam
      ? (rows.find((item) => String(item.seq) === seqParam) ?? null)
      : null;
  const activeEvent = selected ?? linkedEvent;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("auditoria.title")}
        subtitle={
          audit.data ? (
            <span className="text-caption text-text-muted">
              {chain.events === 1 ? t("auditoria.countOne") : t("auditoria.count", { count: chain.events })}
            </span>
          ) : null
        }
        actions={[
          {
            key: "export",
            label: t("auditoria.export"),
            icon: <Download size={14} strokeWidth={1.5} aria-hidden />,
            onClick: () => {
              window.location.assign(auditExportHref(filters));
            },
          },
        ]}
      />
      <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">
        <div className="flex flex-col gap-4">
          {audit.isError ? (
            <ErrorBanner
              title={t("auditoria.loadError")}
              onRetry={() => void audit.refetch()}
            />
          ) : audit.isLoading ? (
            <Skeleton lines={2} />
          ) : (
            <ChainCard
              chain={chain}
              verifying={verify.isPending}
              lastVerify={verify.data ?? null}
              onVerify={isAdmin ? () => verify.mutate() : undefined}
            />
          )}
          <form
            className="grid gap-3 rounded-[10px] border border-border bg-surface p-4 md:grid-cols-5"
            onSubmit={(event) => {
              event.preventDefault();
              apply();
            }}
          >
            <Input
              label={t("auditoria.filters.event")}
              value={draft.event ?? ""}
              onChange={(event) => update("event", event.target.value)}
            />
            <Input
              label={t("auditoria.filters.actor")}
              value={draft.actor ?? ""}
              onChange={(event) => update("actor", event.target.value)}
            />
            <Input
              label={t("auditoria.filters.ticket")}
              value={draft.ticket ?? ""}
              onChange={(event) => update("ticket", event.target.value)}
            />
            <Input
              type="date"
              label={t("auditoria.filters.from")}
              value={draft.from ?? ""}
              onChange={(event) => update("from", event.target.value)}
            />
            <Input
              type="date"
              label={t("auditoria.filters.to")}
              value={draft.to ?? ""}
              onChange={(event) => update("to", event.target.value)}
            />
            <div className="flex items-end gap-2 md:col-span-5">
              <Button type="submit" variant="secondary" size="sm">
                {t("auditoria.filters.apply")}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => {
                  setDraft(EMPTY);
                  setFilters(EMPTY);
                }}
              >
                {t("auditoria.filters.clear")}
              </Button>
            </div>
          </form>
          {audit.isLoading ? (
            <Skeleton lines={8} />
          ) : audit.isError ? null : rows.length === 0 ? (
            <div className="rounded-[10px] border border-border bg-surface">
              <EmptyState
                icon={<ScrollText size={48} strokeWidth={1.25} />}
                title={t("auditoria.emptyTitle")}
                text={t("auditoria.emptyText")}
              />
            </div>
          ) : (
            <AuditTable events={rows} onOpen={setSelected} />
          )}
        </div>
      </div>
      <AuditDrawer
        event={activeEvent}
        onClose={() => {
          setSelected(null);
          if (seqParam) {
            setClosedSeq(seqParam);
          }
        }}
      />
    </div>
  );
}
