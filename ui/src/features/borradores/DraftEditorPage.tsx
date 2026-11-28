import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { ApiError } from "@/api/client";
import type { DraftDetail, DraftMessage, DiffSegment } from "@/api/types";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { ClassBadge } from "@/components/ClassBadge";
import { Dialog } from "@/components/Dialog";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { KeyValue } from "@/components/KeyValue";
import { PaneHeader } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { SlaChip } from "@/components/SlaChip";
import { useNow } from "@/hooks/useNow";
import { Tabs } from "@/components/Tabs";
import { useToast } from "@/components/Toast";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useT } from "@/i18n/useT";
import type { TranslationKey } from "@/i18n/useT";
import { DecisionChips } from "@/features/bandeja/DecisionChips";
import { usePatient } from "@/features/bandeja/hooks";
import { intentLabel, outcomeLabel, reasonView } from "@/features/bandeja/labels";
import { AgentDraftCard } from "@/features/borradores/AgentDraftCard";
import { ApproveDialog } from "@/features/borradores/ApproveDialog";
import { DiffPanel } from "@/features/borradores/DiffPanel";
import { OperatorEditor } from "@/features/borradores/OperatorEditor";
import { ProposedActionsCard } from "@/features/borradores/ProposedActionsCard";
import { RecipientsCard } from "@/features/borradores/RecipientsCard";
import { RejectDialog } from "@/features/borradores/RejectDialog";
import { RiskStrip } from "@/features/borradores/RiskStrip";
import { formatDateTime, formatPercent, formatCalendarDate } from "@/lib/format";
import { draftStatusVariant } from "@/features/borradores/status";
import {
  useApproveDraft,
  useDraft,
  useRejectDraft,
  useSaveDraft,
} from "@/features/borradores/hooks";

function segmentsOf(diff: DraftDetail["diff"]): DiffSegment[] {
  return diff?.segments ?? [];
}

function statsOf(diff: DraftDetail["diff"]): { added: number; removed: number } {
  return {
    added: diff?.stats?.added ?? 0,
    removed: diff?.stats?.removed ?? 0,
  };
}

function OriginalMailTab({ message }: { message: DraftMessage | null }) {
  const t = useT();
  if (!message) {
    return (
      <EmptyState title={t("borradores.originalEmpty")} text={t("borradores.originalEmptyText")} />
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <KeyValue
        items={[
          { key: "subject", label: t("borradores.subject"), value: message.subject },
          {
            key: "from",
            label: t("simulador.from"),
            value: (
              <span className="block truncate" title={message.from_addr}>
                {message.from_addr}
              </span>
            ),
          },
          {
            key: "date",
            label: t("borradores.columns.created"),
            value: formatDateTime(message.date),
          },
        ]}
      />
      <p className="whitespace-pre-wrap text-small leading-[22px] text-text">
        {message.body_text}
      </p>
      {message.quoted_text ? (
        <p className="whitespace-pre-wrap border-l-2 border-border pl-3 text-caption text-text-muted">
          {message.quoted_text}
        </p>
      ) : null}
    </div>
  );
}

function AgentTab({ draft }: { draft: DraftDetail }) {
  const t = useT();
  if (!draft.analysis) {
    return (
      <EmptyState title={t("borradores.agentEmpty")} text={t("borradores.agentEmptyText")} />
    );
  }
  const policy = draft.analysis.policy ?? {};
  const rule = typeof policy.rule_id === "string" ? policy.rule_id : "—";
  const outcome = typeof policy.outcome === "string" ? policy.outcome : "";
  const reasons = Array.isArray(policy.reasons) ? policy.reasons.map(String) : [];
  return (
    <div className="flex flex-col gap-3">
      <KeyValue
        items={[
          {
            key: "intent",
            label: t("borradores.intent"),
            value: intentLabel(draft.analysis.intent, t),
          },
          {
            key: "confidence",
            label: t("borradores.confidence"),
            value: formatPercent(draft.analysis.intent_confidence),
          },
          {
            key: "flags",
            label: t("borradores.flags"),
            value: draft.flag_labels.length > 0 ? draft.flag_labels.join(", ") : "—",
          },
          {
            key: "rule",
            label: t("borradores.rule"),
            value: (
              <span className="flex flex-wrap items-baseline gap-1.5">
                <span>{outcome ? outcomeLabel(outcome, t) : rule}</span>
                {outcome ? (
                  <code className="font-mono text-[11px] text-text-subtle">
                    {rule} · {outcome}
                  </code>
                ) : null}
              </span>
            ),
          },
          {
            key: "reasons",
            label: t("borradores.reasons"),
            value:
              reasons.length > 0 ? (
                <span className="flex flex-col gap-1">
                  {reasons.map((reason) => {
                    const view = reasonView(reason, t);
                    return (
                      <span key={reason} className="flex flex-wrap items-baseline gap-1.5">
                        <span>{view.label}</span>
                        <code className="font-mono text-[11px] text-text-subtle">
                          {view.code}
                        </code>
                      </span>
                    );
                  })}
                </span>
              ) : (
                "—"
              ),
          },
        ]}
      />
      <DecisionChips events={[]} analysis={draft.analysis} runId={draft.run_id} />
    </div>
  );
}

function PatientTab({ patientId }: { patientId: string | null }) {
  const t = useT();
  const patient = usePatient(patientId);
  if (!patientId) {
    return (
      <EmptyState
        title={t("context.patientUnknown")}
        text={t("context.patientUnknownText")}
      />
    );
  }
  if (patient.isLoading) {
    return <Skeleton lines={5} />;
  }
  if (patient.isError || !patient.data) {
    return <ErrorBanner onRetry={() => void patient.refetch()} />;
  }
  return (
    <div className="flex flex-col gap-3">
      <KeyValue
        items={[
          { key: "name", label: t("context.patientName"), value: patient.data.full_name },
          { key: "cedula", label: t("context.patientCedula"), value: patient.data.cedula },
          {
            key: "birth",
            label: t("context.patientBirth"),
            value: formatCalendarDate(patient.data.birth_date),
          },
          { key: "phone", label: t("context.patientPhone"), value: patient.data.phone },
          { key: "email", label: t("context.patientEmail"), value: patient.data.email },
        ]}
      />
      <div className="flex items-center gap-2">
        <ClassBadge level="P1" />
        <ClassBadge level="P2" />
      </div>
    </div>
  );
}

export function DraftEditorPage() {
  const t = useT();
  const now = useNow();
  const navigate = useNavigate();
  const { draftId } = useParams<{ draftId: string }>();
  const { show } = useToast();
  const draft = useDraft(draftId);
  const save = useSaveDraft(draftId);
  const approve = useApproveDraft(draftId);
  const reject = useRejectDraft(draftId);

  const [body, setBody] = useState("");
  const [subject, setSubject] = useState("");
  const [savedBody, setSavedBody] = useState("");
  const [savedSubject, setSavedSubject] = useState("");
  const [diff, setDiff] = useState<{ segments: DiffSegment[]; stats: { added: number; removed: number } }>({
    segments: [],
    stats: { added: 0, removed: 0 },
  });
  const [warnings, setWarnings] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [approveOpen, setApproveOpen] = useState(false);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [leaveOpen, setLeaveOpen] = useState(false);
  const initialized = useRef<string | null>(null);

  useEffect(() => {
    const data = draft.data;
    if (!data || initialized.current === data.id) {
      return;
    }
    initialized.current = data.id;
    setBody(data.body_text);
    setSavedBody(data.body_text);
    setSubject(data.subject);
    setSavedSubject(data.subject);
    const latest = data.revisions.at(-1);
    const latestDiff = latest && latest.rev > 0 ? latest.diff : data.diff;
    setDiff({ segments: segmentsOf(latestDiff), stats: statsOf(latestDiff) });
  }, [draft.data]);

  const dirty = body !== savedBody || subject !== savedSubject;
  const detail = draft.data;

  function errorMessage(error: Error, fallback: string): string {
    if (error instanceof ApiError) {
      if (error.status === 409) {
        return t("borradores.conflict");
      }
      if (error.status === 422) {
        return t("borradores.filterViolations", {
          detail: error.problem?.detail ?? error.message,
        });
      }
    }
    return fallback;
  }

  function saveDraft() {
    if (!detail || save.isPending) {
      return;
    }
    setMessage(null);
    save.mutate(
      { body_text: body, subject },
      {
        onSuccess: (result) => {
          setSavedBody(body);
          setSavedSubject(subject);
          setDiff({ segments: segmentsOf(result.diff), stats: statsOf(result.diff) });
          setWarnings(result.warnings);
          show(t("borradores.saveToast", { revision: result.revision }));
        },
        onError: (error) => setMessage(errorMessage(error, t("borradores.saveError"))),
      },
    );
  }

  function approveNow(acknowledged: boolean) {
    if (!detail) {
      return;
    }
    setMessage(null);
    const payload: {
      body_text?: string;
      subject?: string;
      acknowledged_flags: boolean;
    } = { acknowledged_flags: acknowledged };
    if (body !== savedBody) {
      payload.body_text = body;
    }
    if (subject !== savedSubject) {
      payload.subject = subject;
    }
    approve.mutate(payload, {
      onSuccess: () => {
        setApproveOpen(false);
        show(t("borradores.approveToast"));
        navigate("/borradores");
      },
      onError: (error) =>
        setMessage(errorMessage(error, t("borradores.approveError"))),
    });
  }

  function requestApprove() {
    if (!detail) {
      return;
    }
    if (detail.flags.length > 0 || detail.proposed_actions.length > 0) {
      setApproveOpen(true);
      return;
    }
    approveNow(false);
  }

  function rejectDraft(reason: string, handoff: boolean) {
    setMessage(null);
    reject.mutate(
      { reason, handoff },
      {
        onSuccess: () => {
          setRejectOpen(false);
          show(t("borradores.rejectToast"));
          navigate("/borradores");
        },
        onError: (error) => setMessage(errorMessage(error, t("borradores.rejectError"))),
      },
    );
  }

  function leave() {
    if (dirty) {
      setLeaveOpen(true);
      return;
    }
    navigate("/borradores");
  }

  useEffect(() => {
    if (!dirty) {
      return;
    }
    function onBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  useHotkeys(
    {
      s: (event) => {
        if (event.ctrlKey || event.metaKey) {
          event.preventDefault();
          saveDraft();
        }
      },
      Enter: (event) => {
        if (event.ctrlKey || event.metaKey) {
          event.preventDefault();
          requestApprove();
        }
      },
    },
    { allowInInputs: true },
  );

  if (draft.isLoading) {
    return (
      <div className="flex flex-col gap-4 p-6" aria-label={t("states.loadingLabel")}>
        <Skeleton lines={3} />
        <Skeleton lines={10} />
      </div>
    );
  }
  if (draft.isError || !detail) {
    return (
      <div className="p-6">
        <ErrorBanner onRetry={() => void draft.refetch()} />
      </div>
    );
  }

  const activeDiff = diff;
  const actionLabels = detail.proposed_actions.map((action) => action.human_text);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={t("borradores.heading", { ticket: detail.ticket ?? detail.id })}
        subtitle={
          <span className="flex items-center gap-2">
            <Badge variant={draftStatusVariant(detail.status)}>
              {t(`borradores.statuses.${detail.status}` as TranslationKey)}
            </Badge>
            {detail.sla_state ? (
              <SlaChip state={detail.sla_state} dueAt={detail.sla_due_at} now={now} />
            ) : null}
          </span>
        }
        backLabel={t("borradores.backToQueue")}
        onBack={leave}
        actions={[
          {
            key: "save",
            label: t("borradores.save"),
            onClick: saveDraft,
            variant: "secondary",
          },
          {
            key: "reject",
            label: t("borradores.reject"),
            onClick: () => setRejectOpen(true),
            variant: "secondary",
          },
          {
            key: "approve",
            label: t("borradores.approve"),
            onClick: requestApprove,
            variant: "primary",
          },
        ]}
      />
      <RiskStrip riskLevel={detail.risk_level} flagLabels={detail.flag_labels} />
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-h-0 overflow-auto p-6 scrollbar-thin">
          <div className="mx-auto flex max-w-[980px] flex-col gap-6">
            {message ? (
              <ErrorBanner
                title={t("borradores.errorTitle")}
                message={message}
                onRetry={saveDraft}
              />
            ) : null}
            {warnings.length > 0 ? (
              <div className="rounded-[10px] border border-warning/40 bg-warning-soft p-3 text-small text-warning-fg">
                {t("borradores.saveWarnings", { count: warnings.length })}
              </div>
            ) : null}
            <Tabs
              items={[
                {
                  value: "side",
                  label: t("borradores.tabs.sideBySide"),
                  content: (
                    <div className="grid grid-cols-2 gap-6" data-testid="draft-columns">
                      <AgentDraftCard body={detail.body_text} citations={detail.citations} />
                      <OperatorEditor value={body} onChange={setBody} />
                    </div>
                  ),
                },
                {
                  value: "diff",
                  label: t("borradores.tabs.differences"),
                  content: (
                    <DiffPanel
                      segments={activeDiff.segments}
                      added={activeDiff.stats.added}
                      removed={activeDiff.stats.removed}
                    />
                  ),
                },
              ]}
            />
            <ProposedActionsCard actions={detail.proposed_actions} />
            <RecipientsCard
              recipients={detail.recipients}
              subject={subject}
              onSubjectChange={setSubject}
              inReplyTo={detail.in_reply_to}
            />
            <p className="text-caption text-text-muted">{t("borradores.shortcuts")}</p>
          </div>
        </div>
        <aside className="min-h-0 overflow-auto border-l border-border p-4 scrollbar-thin">
          <Tabs
            items={[
              {
                value: "original",
                label: t("borradores.contextTabs.original"),
                content: <OriginalMailTab message={detail.message} />,
              },
              {
                value: "agent",
                label: t("borradores.contextTabs.agent"),
                content: <AgentTab draft={detail} />,
              },
              {
                value: "patient",
                label: t("borradores.contextTabs.patient"),
                content: <PatientTab patientId={detail.patient_id} />,
              },
            ]}
          />
        </aside>
      </div>

      <ApproveDialog
        open={approveOpen}
        onOpenChange={setApproveOpen}
        flagLabels={detail.flag_labels}
        actions={actionLabels}
        pending={approve.isPending}
        onConfirm={(acknowledged) => approveNow(acknowledged)}
      />
      <RejectDialog
        open={rejectOpen}
        onOpenChange={setRejectOpen}
        pending={reject.isPending}
        onConfirm={rejectDraft}
      />
      <Dialog
        open={leaveOpen}
        onOpenChange={setLeaveOpen}
        title={t("borradores.unsavedTitle")}
        footer={
          <>
            <Button variant="secondary" onClick={() => setLeaveOpen(false)}>
              {t("borradores.keepEditing")}
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                setLeaveOpen(false);
                navigate("/borradores");
              }}
            >
              {t("borradores.discard")}
            </Button>
          </>
        }
      >
        <p className="text-small text-text">{t("borradores.unsavedText")}</p>
      </Dialog>
    </div>
  );
}
