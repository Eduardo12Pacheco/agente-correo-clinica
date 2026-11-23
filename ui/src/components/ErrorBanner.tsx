import { AlertTriangle, RefreshCw } from "lucide-react";

import { Button } from "@/components/Button";
import { useT } from "@/i18n/useT";

export interface ErrorBannerProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
}

export function ErrorBanner({ title, message, onRetry }: ErrorBannerProps) {
  const t = useT();
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-[10px] border border-danger/40 bg-danger-soft p-4 text-danger-fg"
    >
      <AlertTriangle size={20} strokeWidth={1.5} aria-hidden className="mt-0.5 shrink-0" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <p className="text-small font-medium">{title ?? t("states.errorTitle")}</p>
        <p className="text-small">{message ?? t("states.errorText")}</p>
      </div>
      {onRetry ? (
        <Button
          variant="secondary"
          size="sm"
          onClick={onRetry}
          leadingIcon={<RefreshCw size={14} strokeWidth={1.5} aria-hidden />}
        >
          {t("common.retry")}
        </Button>
      ) : null}
    </div>
  );
}
