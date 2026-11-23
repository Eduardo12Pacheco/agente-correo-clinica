import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type { EvalRun, EvalRunDetail, EvalRunList } from "@/api/types";

export function useEvalRuns() {
  return useQuery<EvalRunList>({
    queryKey: queryKeys.evalRuns,
    queryFn: () => fetchJson<EvalRunList>("/eval/runs?limit=20"),
  });
}

export function useEvalRun(id: string | undefined) {
  return useQuery<EvalRunDetail>({
    queryKey: queryKeys.evalRun(id ?? ""),
    queryFn: () => fetchJson<EvalRunDetail>(`/eval/runs/${id}`),
    enabled: Boolean(id),
  });
}

export function useStartEvalRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      fetchJson<EvalRun>("/eval/runs", { method: "POST", body: {} }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.evalRuns });
    },
  });
}
