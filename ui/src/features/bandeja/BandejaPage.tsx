import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { ThreeCol } from "@/components/ThreeCol";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useNow } from "@/hooks/useNow";
import { ContextPane } from "@/features/bandeja/ContextPane";
import { ThreadList } from "@/features/bandeja/ThreadList";
import { ThreadView } from "@/features/bandeja/ThreadView";
import { useThread, useThreads } from "@/features/bandeja/hooks";
import type { ThreadFiltersState } from "@/features/bandeja/ThreadList";

const DEFAULT_FILTERS: ThreadFiltersState = { folder: "INBOX", status: "", q: "" };

export function BandejaPage() {
  const navigate = useNavigate();
  const { threadId } = useParams<{ threadId: string }>();
  const [filters, setFilters] = useState<ThreadFiltersState>(DEFAULT_FILTERS);
  const [contextOpen, setContextOpen] = useState(false);
  const now = useNow();
  const medium = useMediaQuery("(min-width: 1024px)");
  const wide = useMediaQuery("(min-width: 1280px)");

  const threads = useThreads(filters);
  const thread = useThread(threadId);
  const items = threads.data?.items ?? [];

  useHotkeys({
    j: () => {
      if (items.length === 0) {
        return;
      }
      const index = items.findIndex((item) => item.id === threadId);
      const next = items[Math.min(items.length - 1, index + 1)] ?? items[0];
      if (next) {
        navigate(`/bandeja/${next.id}`);
      }
    },
    k: () => {
      if (items.length === 0) {
        return;
      }
      const index = items.findIndex((item) => item.id === threadId);
      const previous = items[Math.max(0, index - 1)] ?? items[0];
      if (previous) {
        navigate(`/bandeja/${previous.id}`);
      }
    },
    Enter: () => {
      if (threadId) {
        navigate(`/bandeja/${threadId}`);
      }
    },
  });

  return (
    <ThreeCol
      list={
        <ThreadList
          threads={items}
          filters={filters}
          onFiltersChange={(next) => {
            setFilters(next);
            setContextOpen(false);
          }}
          selectedId={threadId}
          onSelect={(id) => navigate(`/bandeja/${id}`)}
          loading={threads.isLoading}
          error={threads.isError}
          onRetry={() => void threads.refetch()}
          now={now}
        />
      }
      main={
        <ThreadView
          detail={thread.data}
          loading={thread.isLoading}
          error={thread.isError}
          onRetry={() => void thread.refetch()}
          onBack={medium ? undefined : () => navigate("/bandeja")}
          showContextToggle={medium && !wide && Boolean(thread.data)}
          onOpenContext={() => setContextOpen(true)}
          now={now}
        />
      }
      context={
        thread.data ? (
          <ContextPane
            detail={thread.data}
            now={now}
            onClose={wide ? undefined : () => setContextOpen(false)}
          />
        ) : (
          <div />
        )
      }
      contextOpen={contextOpen}
      onContextOpenChange={setContextOpen}
      mobilePane={threadId ? "main" : "list"}
      contextLabel={undefined}
    />
  );
}
