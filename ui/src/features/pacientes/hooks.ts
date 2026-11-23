import { useQuery } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type { PatientList, ThreadList } from "@/api/types";

export function usePatients(query: string) {
  const term = query.trim();
  const suffix = term ? `?q=${encodeURIComponent(term)}&limit=100` : "?limit=100";
  return useQuery<PatientList>({
    queryKey: queryKeys.patients(term),
    queryFn: () => fetchJson<PatientList>(`/patients${suffix}`),
  });
}

export function usePatientMails(patientId: string | null) {
  return useQuery<ThreadList>({
    queryKey: ["patient", patientId ?? "", "mails"] as const,
    queryFn: () =>
      fetchJson<ThreadList>(`/threads?patient_id=${encodeURIComponent(patientId ?? "")}&limit=200`),
    enabled: Boolean(patientId),
  });
}
