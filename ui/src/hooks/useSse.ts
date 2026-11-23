import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";

/**
 * Subscribes to the API SSE stream and invalidates the query keys affected by
 * each typed event (D35). EventSource reconnects on its own, sending
 * Last-Event-ID so the server replays missed events.
 */
export function useSse(enabled = true): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!enabled || typeof window === "undefined" || typeof EventSource === "undefined") {
      return;
    }
    const source = new EventSource("/api/v1/events", { withCredentials: true });

    const invalidate = (keys: readonly unknown[][]) => {
      for (const key of keys) {
        void queryClient.invalidateQueries({ queryKey: key });
      }
    };

    const handlers: Record<string, () => void> = {
      "mail.received": () => invalidate([["threads"], ["status"]]),
      "thread.updated": () => invalidate([["threads"], ["thread"]]),
      "draft.created": () => invalidate([["drafts"], ["status"], ["threads"]]),
      "draft.updated": () => invalidate([["drafts"], ["draft"]]),
      "draft.sent": () => invalidate([["drafts"], ["threads"], ["status"]]),
      "draft.rejected": () => invalidate([["drafts"], ["threads"], ["status"]]),
      "sla.at_risk": () => invalidate([["sla"], ["threads"], ["drafts"]]),
      "sla.breached": () => invalidate([["sla"], ["threads"], ["drafts"]]),
      "model.status": () => invalidate([["status"]]),
      "mailbox.status": () => invalidate([["status"]]),
      "audit.appended": () => invalidate([["audit"]]),
      "eval.progress": () => invalidate([["eval", "runs"]]),
    };

    const listeners: Array<[string, EventListener]> = [];
    for (const [type, handler] of Object.entries(handlers)) {
      const listener: EventListener = () => handler();
      source.addEventListener(type, listener);
      listeners.push([type, listener]);
    }

    return () => {
      for (const [type, listener] of listeners) {
        source.removeEventListener(type, listener);
      }
      source.close();
    };
  }, [enabled, queryClient]);
}
