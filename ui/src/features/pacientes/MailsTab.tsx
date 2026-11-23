import { Mail } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Skeleton } from "@/components/Skeleton";
import { StatusBadge } from "@/components/StatusBadge";
import { useT } from "@/i18n/useT";
import { formatMoment } from "@/features/borradores/format";
import { usePatientMails } from "@/features/pacientes/hooks";

export function MailsTab({ patientId }: { patientId: string }) {
  const t = useT();
  const navigate = useNavigate();
  const mails = usePatientMails(patientId);

  if (mails.isLoading) {
    return (
      <div className="flex flex-col gap-2" aria-label={t("states.loadingLabel")}>
        {Array.from({ length: 4 }).map((_, index) => (
          <Skeleton key={index} lines={2} />
        ))}
      </div>
    );
  }
  if (mails.isError) {
    return <ErrorBanner onRetry={() => void mails.refetch()} />;
  }
  const items = mails.data?.items ?? [];
  if (items.length === 0) {
    return (
      <EmptyState
        icon={<Mail size={48} strokeWidth={1.25} />}
        title={t("pacientes.mailsEmpty")}
        text={t("pacientes.mailsEmptyText")}
      />
    );
  }
  return (
    <ul className="flex flex-col gap-2">
      {items.map((thread) => (
        <li key={thread.id}>
          <button
            type="button"
            onClick={() => navigate(`/bandeja/${thread.id}`)}
            className="flex w-full flex-col gap-1 rounded-[10px] border border-border bg-surface p-3 text-left transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
          >
            <span className="flex items-center justify-between gap-2">
              <span className="truncate text-small text-text" title={thread.subject}>
                {thread.subject}
              </span>
              <StatusBadge status={thread.status} />
            </span>
            <span className="text-caption text-text-muted">
              {formatMoment(thread.last_message_at)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
