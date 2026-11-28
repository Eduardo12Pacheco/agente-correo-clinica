import { useCallback, useMemo, useState } from "react";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import type { DraftList } from "@/api/types";
import { Badge } from "@/components/Badge";
import type { BadgeVariant } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { useSseEvents } from "@/hooks/useSseEvents";
import { useNow } from "@/hooks/useNow";
import { useT } from "@/i18n/useT";
import { cn } from "@/components/cn";
import { PipelineStepper } from "@/features/bandeja/PipelineStepper";
import { useThread } from "@/features/bandeja/hooks";

const NODES = [
  "ingest",
  "parse_mime",
  "thread_message",
  "triage",
  "detect_injection",
  "classify",
  "extract_entities",
  "verify_identity",
  "agent_draft",
  "compose_draft",
  "decide_policy",
  "send_auto",
  "queue_draft",
  "send_ack",
  "await_approval",
  "apply_decision",
  "finalize",
] as const;

type NodeStatus = "pending" | "running" | "ok" | "error" | "omitted";

const STATUS_LABEL = {
  pending: "pipelineNodePending",
  running: "pipelineNodeRunning",
  ok: "pipelineNodeOk",
  error: "pipelineNodeError",
  omitted: "pipelineNodeOmitted",
} as const;

const STATUS_VARIANT: Record<NodeStatus, BadgeVariant> = {
  pending: "neutral",
  running: "info",
  ok: "success",
  error: "danger",
  omitted: "neutral",
};

const OUTCOME_LABEL = {
  auto_send: "pipelineOutcomeAutoSend",
  queue: "pipelineOutcomeQueue",
  handoff: "pipelineOutcomeHandoff",
  suppress: "pipelineOutcomeSuppress",
  quarantine: "pipelineOutcomeQuarantine",
  human_owned: "pipelineOutcomeHuman",
} as const;

export interface PipelinePanelProps {
  runId: string | null;
  messageId: string | null;
  threadId?: string | null;
  onOpenInbox: () => void;
  onOpenDraft: (draftId: string) => void;
}

interface PanelState {
  runId: string | null;
  statuses: Record<string, NodeStatus>;
  outcome: string | null;
  finished: boolean;
  extraNodes: string[];
}

const EMPTY_PANEL: PanelState = {
  runId: null,
  statuses: {},
  outcome: null,
  finished: false,
  extraNodes: [],
};

export function PipelinePanel({
  runId,
  messageId,
  threadId = null,
  onOpenInbox,
  onOpenDraft,
}: PipelinePanelProps) {
  const t = useT();
  const now = useNow();
  const queryClient = useQueryClient();
  const thread = useThread(threadId ?? undefined);
  const threadEvents = thread.data?.events ?? [];
  const threadAnalysis = thread.data?.analysis ?? null;
  const persisted = threadEvents.length > 0;
  const [panels, setPanels] = useState<Record<string, PanelState>>({});
  const [policyOutcomes, setPolicyOutcomes] = useState<Record<string, string>>({});

  const handler = useCallback(
    (event: { type: string; data: Record<string, unknown> }) => {
      if (event.type === "policy.decided") {
        const message = String(event.data.message_id ?? "");
        if (message) {
          setPolicyOutcomes((previous) => ({
            ...previous,
            [message]: String(event.data.outcome ?? ""),
          }));
        }
        return;
      }
      if (event.type !== "pipeline.step" && event.type !== "pipeline.finished") {
        return;
      }
      const eventRun = String(event.data.run_id ?? "");
      if (!eventRun) {
        return;
      }
      const queuedDraft =
        event.type === "pipeline.step" &&
        event.data.node === "queue_draft" &&
        event.data.status === "ok";
      if (threadId) {
        void queryClient.invalidateQueries({ queryKey: ["thread", threadId] });
      }
      if (eventRun === runId && (queuedDraft || event.type === "pipeline.finished")) {
        // ``policy.decided`` can arrive before ``queue_draft`` commits the row,
        // so the initial lookup may legitimately be empty. The node event is
        // emitted after the draft exists; refetch then instead of caching [].
        void queryClient.invalidateQueries({
          queryKey: ["simulador", "pipeline-draft"],
        });
      }
      setPanels((previous) => {
        const base: PanelState = previous[eventRun] ?? { ...EMPTY_PANEL, runId: eventRun };
        if (event.type === "pipeline.step") {
          const node = String(event.data.node ?? "");
          const status = String(event.data.status ?? "");
          if (!node) {
            return previous;
          }
          const mapped: NodeStatus =
            status === "running" ? "running" : status === "ok" ? "ok" : "error";
          const extraNodes = NODES.includes(node as (typeof NODES)[number])
            ? base.extraNodes
            : base.extraNodes.includes(node)
              ? base.extraNodes
              : [...base.extraNodes, node];
          return {
            ...previous,
            [eventRun]: {
              ...base,
              statuses: { ...base.statuses, [node]: mapped },
              extraNodes,
            },
          };
        }
        return {
          ...previous,
          [eventRun]: {
            ...base,
            outcome: String(event.data.outcome ?? ""),
            finished: true,
          },
        };
      });
    },
    [queryClient, runId, threadId],
  );
  useSseEvents(handler);

  const panel = runId ? (panels[runId] ?? EMPTY_PANEL) : EMPTY_PANEL;
  const statuses = panel.statuses;
  const finished = panel.finished;
  const policy = (threadAnalysis?.policy ?? {}) as Record<string, unknown>;
  const persistedOutcome =
    typeof policy.outcome === "string" ? policy.outcome : null;
  const reportedOutcome =
    panel.outcome ?? (messageId ? (policyOutcomes[messageId] ?? null) : null);
  const outcome =
    reportedOutcome ?? (statuses.queue_draft === "ok" ? "queue" : null) ?? persistedOutcome;
  const nodes = useMemo(() => [...NODES, ...panel.extraNodes], [panel.extraNodes]);

  const needsDraft = outcome === "queue" || outcome === "handoff";
  const drafts = useQuery<DraftList>({
    queryKey: ["simulador", "pipeline-draft", messageId] as const,
    queryFn: () => fetchJson<DraftList>("/drafts?status=pending&limit=200"),
    enabled: needsDraft && Boolean(messageId),
  });
  const draft = drafts.data?.items.find(
    (item) => item.thread_id === threadId || item.message_id === messageId,
  );

  const outcomeKey =
    outcome && outcome in OUTCOME_LABEL
      ? OUTCOME_LABEL[outcome as keyof typeof OUTCOME_LABEL]
      : "pipelineOutcomeOther";

  const outcomeBlock = outcome ? (
    <div className="mt-auto flex flex-col gap-3 border-t border-border pt-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-caption text-text-muted">
          {t("simulador.pipelineOutcome")}
        </span>
        <Badge variant={outcome === "auto_send" ? "success" : "warning"}>
          {t(`simulador.${outcomeKey}`)}
        </Badge>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" onClick={onOpenInbox}>
          {t("simulador.pipelineOpenInbox")}
        </Button>
        {draft ? (
          <Button variant="primary" size="sm" onClick={() => onOpenDraft(draft.id)}>
            {t("simulador.pipelineOpenDraft")}
          </Button>
        ) : null}
      </div>
    </div>
  ) : null;

  return (
    <Card title={t("simulador.pipelineTitle")} className="h-full">
      {persisted ? (
        <div className="flex h-full min-h-0 flex-col gap-4">
          <PipelineStepper
            compact
            events={threadEvents}
            analysis={threadAnalysis}
            now={now}
          />
          {outcomeBlock}
        </div>
      ) : !runId ? (
        <p className="text-small text-text-muted">{t("simulador.pipelineEmpty")}</p>
      ) : (
        <div className="flex h-full min-h-0 flex-col gap-4">
          <ol className="flex flex-col gap-1.5" aria-label={t("simulador.pipelineTitle")}>
            {nodes.map((node) => {
              const status: NodeStatus = statuses[node] ?? (finished ? "omitted" : "pending");
              return (
                <li
                  key={node}
                  data-testid={`pipeline-node-${node}`}
                  data-status={status}
                  className="flex items-center justify-between gap-2"
                >
                  <span
                    className={cn(
                      "font-mono text-caption",
                      status === "pending" || status === "omitted"
                        ? "text-text-muted"
                        : "text-text",
                    )}
                  >
                    {node}
                  </span>
                  <Badge variant={STATUS_VARIANT[status]}>
                    {t(`simulador.${STATUS_LABEL[status]}`)}
                  </Badge>
                </li>
              );
            })}
          </ol>
          {outcomeBlock}
        </div>
      )}
    </Card>
  );
}
