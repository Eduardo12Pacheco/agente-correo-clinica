import { Lock } from "lucide-react";

import { ClassBadge } from "@/components/ClassBadge";
import { ErrorBanner } from "@/components/ErrorBanner";
import { KeyValue } from "@/components/KeyValue";
import { Skeleton } from "@/components/Skeleton";
import { useMe } from "@/api/queries";
import { useClinical } from "@/features/bandeja/hooks";
import { useT } from "@/i18n/useT";

export function ClinicalTab({ patientId }: { patientId: string }) {
  const t = useT();
  const me = useMe();
  const role = me.data?.role;
  const clinical = useClinical(patientId, role === "clinician");

  if (role !== "clinician") {
    return (
      <div
        role="note"
        className="flex items-start gap-3 rounded-[10px] border border-danger/40 bg-danger-soft p-4 text-danger-fg"
      >
        <Lock size={20} strokeWidth={1.5} aria-hidden className="mt-0.5 shrink-0" />
        <div className="flex flex-col gap-1">
          <p className="text-small font-medium">{t("pacientes.clinicalRestricted")}</p>
          <p className="text-small">{t("pacientes.clinicalRestrictedText")}</p>
        </div>
      </div>
    );
  }

  if (clinical.isLoading) {
    return <Skeleton lines={6} />;
  }
  if (clinical.isError || !clinical.data) {
    return <ErrorBanner onRetry={() => void clinical.refetch()} />;
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <ClassBadge level="P3" />
        <span className="text-caption text-text-muted">{t("pacientes.clinicalLocked")}</span>
      </div>
      <KeyValue
        items={[
          { key: "allergies", label: t("pacientes.allergies"), value: clinical.data.allergies },
          {
            key: "treatment",
            label: t("pacientes.treatmentPlan"),
            value: clinical.data.treatment_plan,
          },
          { key: "notes", label: t("pacientes.notes"), value: clinical.data.notes },
          {
            key: "diagnosis",
            label: t("pacientes.lastDiagnosis"),
            value: clinical.data.last_diagnosis,
          },
        ]}
      />
    </div>
  );
}
