import { CheckCircle2, ShieldAlert } from "lucide-react";

import type { AuditChain, ChainStatus } from "@/api/types";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { useT } from "@/i18n/useT";

export interface ChainCardProps {
  chain: AuditChain;
  verifying: boolean;
  lastVerify: ChainStatus | null;
  onVerify?: () => void;
}

export function ChainCard({ chain, verifying, lastVerify, onVerify }: ChainCardProps) {
  const t = useT();
  const intact = lastVerify ? lastVerify.ok : chain.intact;
  const events = lastVerify ? lastVerify.events : chain.events;
  const firstBad = lastVerify ? lastVerify.broken_at : chain.first_bad_seq;
  const brokenAt = firstBad ?? chain.first_bad_seq ?? 0;

  return (
    <Card>
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span
            className={
              intact
                ? "flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-success-soft text-success-fg"
                : "flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-danger-soft text-danger-fg"
            }
            aria-hidden
          >
            {intact ? (
              <CheckCircle2 size={20} strokeWidth={1.5} />
            ) : (
              <ShieldAlert size={20} strokeWidth={1.5} />
            )}
          </span>
          <div className="min-w-0">
            <h3 className={intact ? "text-h3 text-success-fg" : "text-h3 text-danger-fg"}>
              {intact
                ? events === 1
                  ? t("auditoria.chainIntactOne")
                  : t("auditoria.chainIntact", { events })
                : t("auditoria.chainBroken", { seq: brokenAt })}
            </h3>
            <p className="mt-1 text-small text-text-muted">{t("auditoria.chainTitle")}</p>
          </div>
        </div>
        {onVerify ? (
          <Button variant="secondary" size="sm" loading={verifying} onClick={onVerify}>
            {t("auditoria.verifyNow")}
          </Button>
        ) : null}
      </div>
    </Card>
  );
}
