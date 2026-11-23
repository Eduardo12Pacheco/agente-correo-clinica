import { Badge } from "@/components/Badge";
import type { BadgeVariant } from "@/components/Badge";
import type { Appointment } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { formatMoment } from "@/features/borradores/format";

const STATUS_VARIANTS: Record<string, BadgeVariant> = {
  scheduled: "info",
  completed: "success",
  cancelled: "neutral",
  no_show: "warning",
};

export function AppointmentsTab({ appointments }: { appointments: Appointment[] }) {
  const t = useT();
  if (appointments.length === 0) {
    return (
      <EmptyState
        title={t("pacientes.appointmentsEmpty")}
        text={t("pacientes.appointmentsEmptyText")}
      />
    );
  }
  return (
    <ul className="flex flex-col gap-2">
      {appointments.map((appointment) => {
        const serviceKey = `services.${appointment.service_code}` as TranslationKey;
        const statusKey = `pacientes.appointmentStatuses.${appointment.status}` as TranslationKey;
        return (
          <li
            key={appointment.id}
            className="flex items-start justify-between gap-3 rounded-[10px] border border-border bg-surface p-3"
          >
            <div className="flex min-w-0 flex-col gap-0.5">
              <p className="text-small text-text">{t(serviceKey)}</p>
              <p className="text-caption text-text-muted">
                {appointment.practitioner_id} · {appointment.branch} ·{" "}
                {formatMoment(appointment.starts_at)}
              </p>
            </div>
            <Badge variant={STATUS_VARIANTS[appointment.status] ?? "neutral"}>
              {t(statusKey)}
            </Badge>
          </li>
        );
      })}
    </ul>
  );
}
