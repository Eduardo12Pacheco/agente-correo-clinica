import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type {
  DraftDetail,
  DraftList,
  DraftUpdateResponse,
} from "@/api/types";

const QUEUE_LIMIT = 200;

export function useDrafts(status: string, q: string) {
  const params = new URLSearchParams({ status, limit: String(QUEUE_LIMIT) });
  const term = q.trim();
  if (term) {
    params.set("q", term);
  }
  return useQuery<DraftList>({
    queryKey: queryKeys.drafts({ status, q: term }),
    queryFn: () => fetchJson<DraftList>(`/drafts?${params.toString()}`),
  });
}

export function useDraft(id: string | undefined) {
  return useQuery<DraftDetail>({
    queryKey: queryKeys.draft(id ?? ""),
    queryFn: () => fetchJson<DraftDetail>(`/drafts/${id}`),
    enabled: Boolean(id),
  });
}

function useInvalidateDraft(id: string | undefined) {
  const queryClient = useQueryClient();
  return async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["drafts"] }),
      queryClient.invalidateQueries({ queryKey: queryKeys.draft(id ?? "") }),
      queryClient.invalidateQueries({ queryKey: ["threads"] }),
      queryClient.invalidateQueries({ queryKey: ["thread"] }),
      queryClient.invalidateQueries({ queryKey: ["status"] }),
    ]);
  };
}

export interface SaveDraftInput {
  body_text: string;
  subject?: string;
}

export function useSaveDraft(id: string | undefined) {
  const invalidate = useInvalidateDraft(id);
  return useMutation<DraftUpdateResponse, Error, SaveDraftInput>({
    mutationFn: (input) =>
      fetchJson<DraftUpdateResponse>(`/drafts/${id}`, {
        method: "PUT",
        body: input,
      }),
    onSuccess: invalidate,
  });
}

export interface ApproveDraftInput {
  body_text?: string;
  subject?: string;
  acknowledged_flags: boolean;
}

export function useApproveDraft(id: string | undefined) {
  const invalidate = useInvalidateDraft(id);
  return useMutation<DraftDetail, Error, ApproveDraftInput>({
    mutationFn: (input) =>
      fetchJson<DraftDetail>(`/drafts/${id}/approve`, {
        method: "POST",
        body: input,
      }),
    onSuccess: invalidate,
  });
}

export interface RejectDraftInput {
  reason: string;
  handoff: boolean;
}

export function useRejectDraft(id: string | undefined) {
  const invalidate = useInvalidateDraft(id);
  return useMutation<DraftDetail, Error, RejectDraftInput>({
    mutationFn: (input) =>
      fetchJson<DraftDetail>(`/drafts/${id}/reject`, {
        method: "POST",
        body: input,
      }),
    onSuccess: invalidate,
  });
}
