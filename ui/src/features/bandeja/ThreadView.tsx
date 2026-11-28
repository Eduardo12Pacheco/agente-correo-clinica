import { Inbox } from "lucide-react";
import { useState } from "react";

import type { ThreadDetail, ThreadEvent } from "@/api/types";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { Drawer } from "@/components/Drawer";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { PaneHeader } from "@/components/PaneHeader";
import type { PaneAction } from "@/components/PaneHeader";
import { Skeleton } from "@/components/Skeleton";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useT } from "@/i18n/useT";
import { DraftFooter } from "@/features/bandeja/DraftFooter";
import { MessageCard } from "@/features/bandeja/MessageCard";
import { PipelineStepper } from "@/features/bandeja/PipelineStepper";
import { stripTicketTag } from "@/lib/format";
import { useMessageSource, usePendingDraft, useThreadActions } from "@/features/bandeja/hooks";

export interface ThreadViewProps {
  detail: ThreadDetail | undefined;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  onBack?: () => void;
  onOpenContext?: () => void;
  showContextToggle?: boolean;
  now: Date;
}

function eventsFor(
  events: ThreadEvent[],
  date: string,
  nextDate: string | undefined,
): ThreadEvent[] {
  const start = new Date(date).getTime();
  const end = nextDate ? new Date(nextDate).getTime() : Number.POSITIVE_INFINITY;
  return events.filter((event) => {
    const moment = new Date(event.ts).getTime();
    return moment >= start && moment < end;
  });
}

export function ThreadView({
  detail,
  loading,
  error,
  onRetry,
  onBack,
  onOpenContext,
  showContextToggle = false,
  now,
}: ThreadViewProps) {
  const t = useT();
  const compactHeader = useMediaQuery("(min-width: 1280px) and (max-width: 1439px)");
  const [sourceOpen, setSourceOpen] = useState(false);
  const [releaseOpen, setReleaseOpen] = useState(false);
  const pending = usePendingDraft(detail?.thread.id);
  const actions = useThreadActions(detail?.thread.id);
  const latestMessageId = detail?.messages.at(-1)?.id ?? null;
  const source = useMessageSource(sourceOpen ? latestMessageId : null);

  if (loading) {
    return (
      <div className="flex flex-col gap-4 p-4" aria-label={t("states.loadingLabel")}>
        <Skeleton lines={4} />
        <Skeleton lines={8} />
      </div>
    );
  }
  if (error) {
    return (
      <div className="p-4">
        <ErrorBanner onRetry={onRetry} />
      </div>
    );
  }
  if (!detail) {
    return (
      <EmptyState
        icon={<Inbox size={48} strokeWidth={1.25} />}
        title={t("bandeja.selectThread")}
        text={t("bandeja.selectThreadText")}
      />
    );
  }

  const thread = detail.thread;
  const inQuarantine = thread.folder === "Cuarentena";
  const actionList: PaneAction[] = [
    thread.status === "human"
      ? {
          key: "release",
          label: t("bandeja.release"),
          onClick: actions.release,
          variant: "ghost",
        }
      : {
          key: "take",
          label: t("bandeja.take"),
          onClick: actions.take,
          variant: "secondary",
        },
  ];
  if (showContextToggle) {
    actionList.push({
      key: "context",
      label: t("bandeja.openContext"),
      onClick: () => onOpenContext?.(),
      variant: "ghost",
    });
  }
  actionList.push(
    {
      key: "source",
      label: t("bandeja.viewSource"),
      onClick: () => setSourceOpen(true),
      variant: "ghost",
    },
    {
      key: "close",
      label: t("bandeja.closeThread"),
      onClick: actions.close,
      variant: "ghost",
    },
    {
      key: "move",
      label: inQuarantine ? t("bandeja.releaseQuarantine") : t("bandeja.moveQuarantine"),
      onClick: () => {
        if (inQuarantine) {
          setReleaseOpen(true);
        } else {
          actions.move("Cuarentena");
        }
      },
      variant: "ghost",
    },
  );

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PaneHeader
        title={stripTicketTag(thread.subject)}
        subtitle={
          thread.ticket ? (
            <Badge variant="neutral" className="font-mono">
              {thread.ticket}
            </Badge>
          ) : undefined
        }
        onBack={onBack}
        backLabel={t("bandeja.backToList")}
        actions={actionList}
        maxVisible={compactHeader ? 1 : 2}
      />
      <div className="min-h-0 flex-1 overflow-auto scrollbar-thin">
        <PipelineStepper events={detail.events} analysis={detail.analysis} now={now} />
        <div className="flex flex-col gap-6 px-4 py-4">
          {detail.messages.map((message, index) => {
            const window = eventsFor(
              detail.events,
              message.date,
              detail.messages[index + 1]?.date,
            );
            const injectionAuditSeq =
              message.injection_audit_seq ??
              window.find((event) => event.event === "guardrail.injection")?.seq ??
              null;
            return (
              <MessageCard
                key={message.id}
                message={message}
                decisionEvents={detail.events}
                decisionAnalysis={detail.analysis}
                decisionRunId={detail.run_id}
                injectionAuditSeq={injectionAuditSeq}
              />
            );
          })}
        </div>
      </div>
      {pending.summary ? <DraftFooter draft={pending.summary} now={now} /> : null}

      <Drawer
        open={sourceOpen}
        onOpenChange={setSourceOpen}
        title={t("bandeja.sourceTitle")}
      >
        {source.isLoading ? (
          <Skeleton lines={10} />
        ) : source.isError ? (
          <ErrorBanner
            title={t("bandeja.sourceError")}
            onRetry={() => void source.refetch()}
          />
        ) : (
          <pre className="whitespace-pre-wrap font-mono text-[12px] leading-5 text-text">
            {source.data}
          </pre>
        )}
      </Drawer>

      <Dialog
        open={releaseOpen}
        onOpenChange={setReleaseOpen}
        title={t("bandeja.releaseTitle")}
        description={t("bandeja.releaseText")}
        footer={
          <>
            <Button variant="secondary" onClick={() => setReleaseOpen(false)}>
              {t("common.cancel")}
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setReleaseOpen(false);
                actions.move("INBOX");
              }}
            >
              {t("bandeja.releaseConfirm")}
            </Button>
          </>
        }
      >
        <p className="text-small text-text-muted">{thread.subject}</p>
      </Dialog>
    </div>
  );
}
