import { Lock } from "lucide-react";

import type { PatientDetail } from "@/api/types";
import { ClassBadge } from "@/components/ClassBadge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { KeyValue } from "@/components/KeyValue";
import { Skeleton } from "@/components/Skeleton";
import { useT } from "@/i18n/useT";
import { useClinical, usePatient } from "@/features/bandeja/hooks";
import type { Role } from "@/api/types";
import { formatCalendarDate } from "@/lib/format";

export interface PatientTabProps {
  patientId: string | null;
  role: Role | undefined;
}

export function PatientTab({ patientId, role }: PatientTabProps) {
  const t = useT();
  const patient = usePatient(patientId);
  const clinical = useClinical(patientId, role === "clinician");

  if (!patientId) {
    return (
      <EmptyState
        icon={<Lock size={48} strokeWidth={1.25} />}
        title={t("context.patientUnknown")}
        text={t("context.patientUnknownText")}
      />
    );
  }
  if (patient.isLoading) {
    return <Skeleton lines={8} />;
  }
  if (patient.isError || !patient.data) {
    return <ErrorBanner onRetry={() => void patient.refetch()} />;
  }
  const value: PatientDetail = patient.data;
  return (
    <div className="flex flex-col gap-4">
      <KeyValue
        items={[
          { key: "id", label: "ID", value: value.id, mono: true },
          { key: "name", label: t("context.patientName"), value: value.full_name },
          { key: "cedula", label: t("context.patientCedula"), value: value.cedula, mono: true },
          { key: "birth", label: t("context.patientBirth"), value: formatCalendarDate(value.birth_date) },
          { key: "phone", label: t("context.patientPhone"), value: value.phone },
          { key: "email", label: t("context.patientEmail"), value: value.email },
          {
            key: "branch",
            label: t("context.patientBranch"),
            value: value.preferred_branch ?? t("context.notAvailable"),
          },
          {
            key: "insurer",
            label: t("context.patientInsurer"),
            value: value.insurer ?? t("context.notAvailable"),
          },
        ]}
      />
      <section className="flex flex-col gap-2">
        <div className="flex items-center gap-2">
          <h4 className="text-section-label text-text-muted">{t("context.clinicalTitle")}</h4>
          <ClassBadge level="P3" />
        </div>
        {role === "clinician" ? (
          clinical.isLoading ? (
            <Skeleton lines={4} />
          ) : clinical.data ? (
            <KeyValue
              items={[
                { key: "allergies", label: t("context.allergies"), value: clinical.data.allergies },
                {
                  key: "treatment",
                  label: t("context.treatmentPlan"),
                  value: clinical.data.treatment_plan,
                },
                {
                  key: "diagnosis",
                  label: t("context.lastDiagnosis"),
                  value: clinical.data.last_diagnosis,
                },
                { key: "notes", label: t("context.notes"), value: clinical.data.notes, mono: true },
              ]}
            />
          ) : (
            <ErrorBanner onRetry={() => void clinical.refetch()} />
          )
        ) : (
          <p
            role="note"
            className="flex items-start gap-2 rounded-[6px] border border-danger/40 bg-danger-soft px-3 py-2 text-caption text-danger-fg"
          >
            <Lock size={14} strokeWidth={1.5} aria-hidden className="mt-0.5 shrink-0" />
            <span>
              {t("context.clinicalRestricted")}. {t("context.clinicalRestrictedText")}
            </span>
          </p>
        )}
      </section>
    </div>
  );
}
