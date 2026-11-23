import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type {
  PatientList,
  ScenarioList,
  SimulatorAccepted,
  SimulatorEmailPayload,
  SimulatorMailbox,
} from "@/api/types";
import { useToast } from "@/components/Toast";
import { useT } from "@/i18n/useT";

export function usePersonas() {
  return useQuery<PatientList>({
    queryKey: ["simulador", "personas"] as const,
    queryFn: () => fetchJson<PatientList>("/patients?limit=200"),
    staleTime: 300_000,
  });
}

export function useMailbox(address: string, folder: string) {
  return useQuery<SimulatorMailbox>({
    queryKey: ["simulador", "mailbox", address, folder] as const,
    queryFn: () =>
      fetchJson<SimulatorMailbox>(
        `/channels/simulator/mailbox?address=${encodeURIComponent(address)}&folder=${encodeURIComponent(folder)}`,
      ),
    enabled: address.length > 2,
  });
}

export function useScenarios(enabled = true) {
  return useQuery<ScenarioList>({
    queryKey: ["simulador", "scenarios"] as const,
    queryFn: () => fetchJson<ScenarioList>("/channels/simulator/scenarios"),
    enabled,
    staleTime: 300_000,
  });
}

export interface SimulatorSendHandlers {
  onSent: (accepted: SimulatorAccepted, copy?: SimulatorCopy) => void;
}

export interface SimulatorCopy {
  subject: string;
  body: string;
  to: string;
}

export function useSimulatorSender({ onSent }: SimulatorSendHandlers) {
  const queryClient = useQueryClient();
  const t = useT();
  const { show } = useToast();

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["simulador", "mailbox"] });
    await queryClient.invalidateQueries({ queryKey: queryKeys.threads() });
    await queryClient.invalidateQueries({ queryKey: ["drafts"] });
  };

  const compose = useMutation({
    mutationFn: (payload: SimulatorEmailPayload) =>
      fetchJson<SimulatorAccepted>("/channels/simulator/emails", {
        method: "POST",
        body: {
          from: payload.from,
          to: payload.to,
          subject: payload.subject,
          body: payload.body,
          in_reply_to: payload.in_reply_to,
          references: payload.references,
          attachment_sample: payload.attachment_sample,
        },
      }),
    onSuccess: async (accepted, payload) => {
      await refresh();
      show(t("simulador.sentToast"));
      onSent(accepted, {
        subject: payload.subject,
        body: payload.body,
        to: payload.to ?? "citas@ceibo-dental.example",
      });
    },
    onError: () => show(t("states.errorText"), "danger"),
  });

  const scenario = useMutation({
    mutationFn: async (ids: string[]) => {
      let accepted: SimulatorAccepted | null = null;
      for (const id of ids) {
        accepted = await fetchJson<SimulatorAccepted>(
          `/channels/simulator/scenarios/${encodeURIComponent(id)}/send`,
          { method: "POST", body: {} },
        );
      }
      if (accepted === null) {
        throw new Error("empty playlist");
      }
      return accepted;
    },
    onSuccess: async (accepted) => {
      await refresh();
      show(t("simulador.scenarioSentToast"));
      onSent(accepted);
    },
    onError: () => show(t("states.errorText"), "danger"),
  });

  return {
    sendCompose: compose.mutate,
    sendScenario: (id: string) => scenario.mutate([id]),
    playScenario: (ids: string[]) => scenario.mutate(ids),
    sending: compose.isPending || scenario.isPending,
  };
}

const TICKET_RE = /\[CEI-\d{4}-\d{6}\]\s*$/;

export function replySubject(subject: string): string {
  const withoutTicket = subject.replace(TICKET_RE, "").trim();
  const withoutPrefix = withoutTicket.replace(/^(re|rv|fw|fwd|reenviado|enc)\s*:\s*/i, "");
  return `Re: ${withoutPrefix}`;
}

export function bodyPreview(body: string): string {
  return body.split("\n")[0]?.slice(0, 160) ?? "";
}

export const SCENARIO_PLAYLISTS: Record<string, string[]> = {
  E01: ["E01", "E02", "E03"],
  E04: ["E04", "E05", "E06"],
  J03: ["J03", "J04", "J05", "J06"],
};
