import { Users } from "lucide-react";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { Badge } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { PaneHeader } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { useT } from "@/i18n/useT";
import { PatientDrawer } from "@/features/pacientes/PatientDrawer";
import { PatientsTable } from "@/features/pacientes/PatientsTable";
import { usePatients } from "@/features/pacientes/hooks";

export function PacientesPage() {
  const t = useT();
  const navigate = useNavigate();
  const { patientId } = useParams<{ patientId: string }>();
  const [query, setQuery] = useState("");
  const patients = usePatients(query);
  const items = patients.data?.items ?? [];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("pacientes.title")}
        subtitle={
          <Badge variant="neutral">{items.length === 1 ? t("pacientes.countOne") : t("pacientes.count", { count: items.length })}</Badge>
        }
      />
      <div className="shrink-0 border-b border-border p-3">
        <div className="w-full md:max-w-[320px]">
          <Input
            type="search"
            label={t("common.search")}
            placeholder={t("pacientes.searchPlaceholder")}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">
        {patients.isLoading ? (
          <div className="flex flex-col gap-3" aria-label={t("states.loadingLabel")}>
            {Array.from({ length: 8 }).map((_, index) => (
              <Skeleton key={index} />
            ))}
          </div>
        ) : patients.isError ? (
          <ErrorBanner onRetry={() => void patients.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Users size={48} strokeWidth={1.25} />}
            title={t("pacientes.emptyTitle")}
            text={t("pacientes.emptyText")}
          />
        ) : (
          <PatientsTable
            patients={items}
            onOpen={(patient) => navigate(`/pacientes/${patient.id}`)}
          />
        )}
      </div>
      <PatientDrawer
        patientId={patientId ?? null}
        open={Boolean(patientId)}
        onClose={() => navigate("/pacientes")}
      />
    </div>
  );
}
