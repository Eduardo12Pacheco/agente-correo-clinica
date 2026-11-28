import { useEffect, useState } from "react";

import { useStatus } from "@/api/queries";

interface LiveClock {
  now: Date;
  at: number;
}

/**
 * Clock for SLA countdowns.
 *
 * The operator console is a demo, so the server publishes its clinic clock in
 * `/status` (fixed to the 2026-12-01 seed date in demo mode).  Reading it from
 * the query cache (without fetching on its own) keeps every screen on the same
 * clock as the seeded messages.  A real deployment gets the server time at the
 * moment the status was fetched plus the local elapsed time.
 */
export function useNow(intervalMs = 60_000): Date {
  const { data, dataUpdatedAt } = useStatus(false);
  const [live, setLive] = useState<LiveClock>(() => ({ now: new Date(0), at: 0 }));

  useEffect(() => {
    const tick = () => setLive({ now: new Date(), at: Date.now() });
    tick();
    const timer = window.setInterval(tick, intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);

  const elapsed = Math.max(0, live.at - dataUpdatedAt);
  if (!data?.clock) {
    return live.now;
  }
  return new Date(new Date(data.clock).getTime() + elapsed);
}
