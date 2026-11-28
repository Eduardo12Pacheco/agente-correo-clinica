import { useState } from "react";

import { Drawer } from "@/components/Drawer";
import { ErrorBanner } from "@/components/ErrorBanner";
import { KeyValue } from "@/components/KeyValue";
import { Skeleton } from "@/components/Skeleton";
import { Tabs } from "@/components/Tabs";
import { useT } from "@/i18n/useT";
import { usePatient } from "@/features/bandeja/hooks";
import { formatDate, formatDateTime, formatCalendarDate } from "@/lib/format";
import { AppointmentsTab } from "@/features/pacientes/AppointmentsTab";
import { ClinicalTab } from "@/features/pacientes/ClinicalTab";
import { MailsTab } from "@/features/pacientes/MailsTab";

export interface PatientDrawerProps {
  patientId: string | null;
  open: boolean;
  onClose: () => void;
}

export function PatientDrawer({ patientId, open, onClose }: PatientDrawerProps) {
  const t = useT();
  const patient = usePatient(patientId);
  const [tab, setTab] = useState("data");
  const detail = patient.data;

  return (
    <Drawer open={open} onOpenChange={(next) => (!next ? onClose() : undefined)} title={detail?.full_name ?? t("pacientes.selectPatient")}>
      {patient.isLoading ? (
        <div className="flex flex-col gap-3" aria-label={t("states.loadingLabel")}>
          <Skeleton lines={6} />
        </div>
      ) : patient.isError || !detail || !patientId ? (
        <ErrorBanner onRetry={() => void patient.refetch()} />
      ) : (
        <Tabs
          value={tab}
          onValueChange={setTab}
          items={[
            {
              value: "data",
              label: t("pacientes.tabs.data"),
              content: (
                <div className="flex flex-col gap-4">
                  <KeyValue
                    items={[
                      { key: "cedula", label: t("pacientes.fields.cedula"), value: detail.cedula },
                      {
                        key: "birth",
                        label: t("pacientes.fields.birth"),
                        value: formatCalendarDate(detail.birth_date),
                      },
                      { key: "sex", label: t("pacientes.fields.sex"), value: detail.sex },
                      { key: "phone", label: t("pacientes.fields.phone"), value: detail.phone },
                      { key: "email", label: t("pacientes.fields.email"), value: detail.email },
                      {
                        key: "branch",
                        label: t("pacientes.fields.branch"),
                        value: detail.preferred_branch ?? "—",
                      },
                      {
                        key: "insurer",
                        label: t("pacientes.fields.insurer"),
                        value: detail.insurer ?? "—",
                      },
                      {
                        key: "guardian",
                        label: t("pacientes.fields.guardian"),
                        value: detail.guardian_name ?? "—",
                      },
                      {
                        key: "consent",
                        label: t("pacientes.fields.consent"),
                        value: formatDateTime(detail.consent_lopdp_at),
                      },
                      {
                        key: "erased",
                        label: t("pacientes.fields.erased"),
                        value: detail.erased_at ? formatDate(detail.erased_at) : "—",
                      },
                    ]}
                  />
                </div>
              ),
            },
            {
              value: "appointments",
              label: t("pacientes.tabs.appointments"),
              content: <AppointmentsTab appointments={detail.appointments} />,
            },
            {
              value: "mails",
              label: t("pacientes.tabs.mails"),
              content: <MailsTab patientId={patientId} />,
            },
            {
              value: "clinical",
              label: t("pacientes.tabs.clinical"),
              content: <ClinicalTab patientId={patientId} />,
            },
          ]}
        />
      )}
    </Drawer>
  );
}
