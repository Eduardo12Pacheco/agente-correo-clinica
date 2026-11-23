import { useQuery } from "@tanstack/react-query";

import { fetchJson, me } from "@/api/client";
import type { Me, Status } from "@/api/types";

export const queryKeys = {
  me: ["me"] as const,
  status: ["status"] as const,
  threads: (filters: object = {}) => ["threads", filters] as const,
  thread: (id: string) => ["thread", id] as const,
  drafts: (filters: Record<string, unknown> = {}) => ["drafts", filters] as const,
  draft: (id: string) => ["draft", id] as const,
  patients: (query = "") => ["patients", query] as const,
  patient: (id: string) => ["patient", id] as const,
  audit: (filters: Record<string, unknown> = {}) => ["audit", filters] as const,
  auditVerify: ["audit", "verify"] as const,
  traces: ["traces"] as const,
  trace: (id: string) => ["trace", id] as const,
  evalRuns: ["eval", "runs"] as const,
  evalRun: (id: string) => ["eval", "run", id] as const,
  settings: ["settings"] as const,
  accounts: ["mail", "accounts"] as const,
  policy: ["policy"] as const,
  sla: ["sla"] as const,
};

export function useMe() {
  return useQuery<Me>({
    queryKey: queryKeys.me,
    queryFn: me,
    retry: false,
    staleTime: 60_000,
  });
}

export function useStatus(enabled = true) {
  return useQuery<Status>({
    queryKey: queryKeys.status,
    queryFn: () => fetchJson<Status>("/status"),
    enabled,
    refetchInterval: 30_000,
    staleTime: 10_000,
  });
}
