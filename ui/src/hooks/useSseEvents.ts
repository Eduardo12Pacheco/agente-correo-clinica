import { useEffect } from "react";

export interface SseEvent {
  type: string;
  data: Record<string, unknown>;
}

/** Subscribe to the typed SSE events rebroadcast by `useSse`. */
export function useSseEvents(handler: (event: SseEvent) => void): void {
  useEffect(() => {
    const listener = (event: Event) => {
      handler((event as CustomEvent<SseEvent>).detail);
    };
    window.addEventListener("clinic:sse", listener);
    return () => window.removeEventListener("clinic:sse", listener);
  }, [handler]);
}
