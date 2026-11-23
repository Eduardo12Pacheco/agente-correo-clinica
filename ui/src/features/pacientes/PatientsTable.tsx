import { Badge } from "@/components/Badge";
import { Table } from "@/components/Table";
import type { Column } from "@/components/Table";
import type { PatientSummary } from "@/api/types";
import { useT } from "@/i18n/useT";
import { formatMoment } from "@/features/borradores/format";

export interface PatientsTableProps {
  patients: PatientSummary[];
  onOpen: (patient: PatientSummary) => void;
}

export function PatientsTable({ patients, onOpen }: PatientsTableProps) {
  const t = useT();
  const columns: Column<PatientSummary>[] = [
    {
      key: "id",
      header: t("pacientes.columns.id"),
      render: (patient) => <span className="font-mono text-caption">{patient.id}</span>,
    },
    {
      key: "name",
      header: t("pacientes.columns.name"),
      render: (patient) => (
        <span className="block max-w-[200px] truncate" title={patient.full_name}>
          {patient.full_name}
        </span>
      ),
    },
    {
      key: "phone",
      header: t("pacientes.columns.phone"),
      render: (patient) => <span className="whitespace-nowrap">{patient.phone}</span>,
    },
    {
      key: "email",
      header: t("pacientes.columns.email"),
      render: (patient) => (
        <span className="block max-w-[240px] truncate" title={patient.email}>
          {patient.email}
        </span>
      ),
    },
    {
      key: "branch",
      header: t("pacientes.columns.branch"),
      render: (patient) => patient.preferred_branch ?? "—",
    },
    {
      key: "insurer",
      header: t("pacientes.columns.insurer"),
      render: (patient) =>
        patient.insurer ?? (
          <span className="text-text-muted">{t("pacientes.noInsurer")}</span>
        ),
    },
    {
      key: "minor",
      header: t("pacientes.columns.minor"),
      render: (patient) =>
        patient.is_minor ? <Badge variant="info">{t("pacientes.minor")}</Badge> : "—",
    },
    {
      key: "next",
      header: t("pacientes.columns.next"),
      render: (patient) =>
        patient.next_appointment ? (
          <span className="whitespace-nowrap text-caption">
            {formatMoment(patient.next_appointment.starts_at)}
          </span>
        ) : (
          <span className="text-text-muted">{t("pacientes.noNext")}</span>
        ),
    },
  ];

  return (
    <Table
      columns={columns}
      rows={patients}
      rowKey={(patient) => patient.id}
      onRowClick={onOpen}
      emptyTitle={t("pacientes.emptyTitle")}
      emptyText={t("pacientes.emptyText")}
      caption={t("pacientes.title")}
    />
  );
}
