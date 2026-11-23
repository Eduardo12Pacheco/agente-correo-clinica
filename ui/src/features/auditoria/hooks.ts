import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type { AuditList, ChainStatus } from "@/api/types";

export interface AuditFilters {
  event?: string;
  actor?: string;
  ticket?: string;
  from?: string;
  to?: string;
}

function params(filters: AuditFilters, limit = 200): string {
  const search = new URLSearchParams({ limit: String(limit) });
  for (const [key, value] of Object.entries(filters)) {
    if (value) {
      search.set(key, value);
    }
  }
  return search.toString();
}

export function useAudit(filters: AuditFilters) {
  return useQuery<AuditList>({
    queryKey: queryKeys.audit(filters as Record<string, unknown>),
    queryFn: () => fetchJson<AuditList>(`/audit?${params(filters)}`),
  });
}

export function useVerifyAudit() {
  const queryClient = useQueryClient();
  return useMutation<ChainStatus, Error, void>({
    mutationFn: () => fetchJson<ChainStatus>("/audit/verify"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["audit"] }),
  });
}

export function auditExportHref(filters: AuditFilters): string {
  return `/api/v1/audit/export.csv?${params(filters, 10_000)}`;
}
