import { useQuery } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type { TraceDetail, TraceList } from "@/api/types";

export function useTraces() {
  return useQuery<TraceList>({
    queryKey: queryKeys.traces,
    queryFn: () => fetchJson<TraceList>("/traces?limit=100"),
  });
}

export function useTrace(id: string | undefined) {
  return useQuery<TraceDetail>({
    queryKey: queryKeys.trace(id ?? ""),
    queryFn: () => fetchJson<TraceDetail>(`/traces/${id}`),
    enabled: Boolean(id),
  });
}
