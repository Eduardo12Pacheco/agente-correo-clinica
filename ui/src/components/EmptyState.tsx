import type { ReactNode } from "react";

import { Button } from "@/components/Button";
import { useT } from "@/i18n/useT";

export interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  text: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({ icon, title, text, actionLabel, onAction }: EmptyStateProps) {
  const t = useT();
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center">
      {icon ? <div className="text-text-muted" aria-hidden>{icon}</div> : null}
      <h3 className="text-h3 text-text">{title}</h3>
      <p className="max-w-[380px] text-small text-text-muted">{text}</p>
      {actionLabel && onAction ? (
        <Button variant="primary" size="md" onClick={onAction}>
          {actionLabel}
        </Button>
      ) : null}
      <span className="sr-only">{t("states.emptyTitle")}</span>
    </div>
  );
}
