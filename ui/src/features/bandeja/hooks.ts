import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import { fetchJson } from "@/api/client";
import { queryKeys, useMe } from "@/api/queries";
import type {
  ClinicalView,
  DraftDetail,
  DraftList,
  DraftSummary,
  PatientDetail,
  ThreadDetail,
  ThreadList,
} from "@/api/types";
import { useToast } from "@/components/Toast";
import { useT } from "@/i18n/useT";

export interface ThreadFilters {
  folder: string;
  status: string;
  q: string;
}

function threadParams(filters: ThreadFilters): string {
  const params = new URLSearchParams();
  if (filters.folder) {
    params.set("folder", filters.folder);
  }
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.q.trim()) {
    params.set("q", filters.q.trim());
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function useThreads(filters: ThreadFilters) {
  return useQuery<ThreadList>({
    queryKey: queryKeys.threads(filters),
    queryFn: () => fetchJson<ThreadList>(`/threads${threadParams(filters)}`),
  });
}

export function useThread(id: string | undefined) {
  return useQuery<ThreadDetail>({
    queryKey: queryKeys.thread(id ?? ""),
    queryFn: () => fetchJson<ThreadDetail>(`/threads/${id}`),
    enabled: Boolean(id),
  });
}

export function usePendingDraft(threadId: string | undefined) {
  const list = useQuery<DraftList>({
    queryKey: queryKeys.drafts({ status: "pending", scope: "bandeja" }),
    queryFn: () => fetchJson<DraftList>("/drafts?status=pending&limit=200"),
    enabled: Boolean(threadId),
  });
  const summary: DraftSummary | undefined = list.data?.items.find(
    (item) => item.thread_id === threadId,
  );
  const detail = useQuery<DraftDetail>({
    queryKey: queryKeys.draft(summary?.id ?? ""),
    queryFn: () => fetchJson<DraftDetail>(`/drafts/${summary?.id}`),
    enabled: Boolean(summary),
  });
  return { summary, detail, loading: list.isLoading || detail.isLoading };
}

export function usePatient(id: string | null | undefined) {
  return useQuery<PatientDetail>({
    queryKey: queryKeys.patient(id ?? ""),
    queryFn: () => fetchJson<PatientDetail>(`/patients/${id}`),
    enabled: Boolean(id),
  });
}

export function useClinical(id: string | null | undefined, enabled: boolean) {
  const { data: me } = useMe();
  return useQuery<ClinicalView>({
    queryKey: ["patient", id ?? "", "clinical"] as const,
    queryFn: () => fetchJson<ClinicalView>(`/patients/${id}/clinical`),
    enabled: Boolean(id) && enabled && me?.role === "clinician",
  });
}

export function useMessageSource(messageId: string | null) {
  return useQuery<string>({
    queryKey: ["message", messageId ?? "", "source"] as const,
    queryFn: async () => {
      const response = await fetch(`/api/v1/messages/${messageId}/source`, {
        credentials: "same-origin",
        headers: { Accept: "text/plain" },
      });
      if (!response.ok) {
        throw new Error(String(response.status));
      }
      return response.text();
    },
    enabled: Boolean(messageId),
  });
}

export function useThreadActions(threadId: string | undefined, onDone?: () => void) {
  const queryClient = useQueryClient();
  const t = useT();
  const { show } = useToast();

  const invalidate = useCallback(async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["threads"] }),
      queryClient.invalidateQueries({ queryKey: ["thread"] }),
      queryClient.invalidateQueries({ queryKey: ["status"] }),
      queryClient.invalidateQueries({ queryKey: ["drafts"] }),
    ]);
  }, [queryClient]);

  const post = useMutation({
    mutationFn: async ({ action, body }: { action: string; body?: unknown }) => {
      if (!threadId) {
        throw new Error("missing thread");
      }
      return fetchJson<ThreadDetail>(`/threads/${threadId}/${action}`, {
        method: "POST",
        body: body ?? {},
      });
    },
    onSuccess: async (_data, variables) => {
      await invalidate();
      const messages: Record<string, string> = {
        take: t("bandeja.takeToast"),
        release: t("bandeja.releaseToast"),
        close: t("bandeja.closeToast"),
        move: t("bandeja.movedToast"),
      };
      show(messages[variables.action] ?? t("bandeja.movedToast"));
      onDone?.();
    },
    onError: () => {
      show(t("states.errorText"), "danger");
    },
  });

  return {
    take: () => post.mutate({ action: "take" }),
    release: () => post.mutate({ action: "release" }),
    close: () => post.mutate({ action: "close" }),
    move: (folder: string) => post.mutate({ action: "move", body: { folder } }),
    pending: post.isPending,
  };
}

/** A wall clock that ticks every `intervalMs` for SLA countdowns. */
export function useNow(intervalMs = 60_000): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}
