/**
 * The single formatting module of the console (DESIGN §9 and §10).
 *
 * Every screen, chart axis and tooltip imports its dates, numbers, durations,
 * latencies, IDs and ticket helpers from here so the locale and the units can
 * never drift between features.
 */

const CLINIC_TIME_ZONE = "America/Guayaquil";
const NBSP = "\u00a0";
const TICKET_TAG = /\s*\[\s*CEI-\d{4}-\d{6}\s*\]/gi;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const DATE_TIME = new Intl.DateTimeFormat("es-EC", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: CLINIC_TIME_ZONE,
});

const DATE_ONLY = new Intl.DateTimeFormat("es-EC", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: CLINIC_TIME_ZONE,
});

const CALENDAR_DATE = new Intl.DateTimeFormat("es-EC", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

const CLOCK = new Intl.DateTimeFormat("es-EC", {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: CLINIC_TIME_ZONE,
});

const DAY_KEY = new Intl.DateTimeFormat("en-CA", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  timeZone: CLINIC_TIME_ZONE,
});

function asDate(value: string | Date | null | undefined): Date | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** "1 dic 2026, 09:05" — no seconds, no a.m./p.m. */
export function formatDateTime(value: string | Date | null | undefined): string {
  const date = asDate(value);
  return date ? DATE_TIME.format(date) : "—";
}

/** "1 dic 2026" for date-only fields such as erasure timestamps. */
export function formatDate(value: string | Date | null | undefined): string {
  const date = asDate(value);
  return date ? DATE_ONLY.format(date) : "—";
}

/** Date-only ISO values (birth dates) without shifting the calendar day. */
export function formatCalendarDate(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!match) {
    return formatDate(value);
  }
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
  return Number.isNaN(date.getTime()) ? "—" : CALENDAR_DATE.format(date);
}

/** "09:05" for same-day timestamps. */
export function formatClock(value: string | Date | null | undefined): string {
  const date = asDate(value);
  return date ? CLOCK.format(date) : "—";
}

/** Time-only for today, canonical date-time otherwise. */
export function formatRelativeDay(value: string | Date | null | undefined, now: Date): string {
  const date = asDate(value);
  if (!date) {
    return "—";
  }
  return DAY_KEY.format(date) === DAY_KEY.format(now) ? formatClock(date) : formatDateTime(date);
}

/** Spanish number with a capped number of decimals (comma separator). */
export function formatNumber(value: number, digits = 2): string {
  return new Intl.NumberFormat("es-EC", {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  }).format(value);
}

/** "76,2 %" with a non-breaking space, one decimal, value in 0..1. */
export function formatPercent(value: number): string {
  return `${new Intl.NumberFormat("es-EC", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(value * 100)}${NBSP}%`;
}

/** "IC 95 %: 0,67–0,82" for confidence intervals expressed in 0..1. */
export function formatConfidenceInterval(low: number, high: number, level = 95): string {
  return `IC ${level}${NBSP}%: ${formatNumber(low, 2)}–${formatNumber(high, 2)}`;
}

/** DESIGN §9 durations: "<1 s", "12 s", "4 min 05 s", "2 h 15 min". */
export function formatDuration(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const ms = Math.max(0, value);
  if (ms < 1000) {
    return "<1 s";
  }
  const totalSeconds = Math.round(ms / 1000);
  if (totalSeconds < 60) {
    return `${totalSeconds} s`;
  }
  if (ms < 3_600_000) {
    const minutes = Math.floor(totalSeconds / 60);
    const seconds = totalSeconds % 60;
    return `${minutes} min ${String(seconds).padStart(2, "0")} s`;
  }
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  return `${hours} h ${minutes} min`;
}

/** Latencies use exactly one unit: "420 ms" or "1,9 s". */
export function formatLatency(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const ms = Math.max(0, value);
  if (ms < 1000) {
    return `${Math.round(ms)} ms`;
  }
  return `${new Intl.NumberFormat("es-EC", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(ms / 1000)} s`;
}

export function formatBytes(size: number): string {
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${Math.round(size / 1024)} KB`;
  }
  return `${formatNumber(size / (1024 * 1024), 1)} MB`;
}

/** First 8 characters of a UUID or hash, never truncating ticket numbers. */
export function shortId(value: string): string {
  if (UUID.test(value)) {
    return value.slice(0, 8);
  }
  return value;
}

export function shortHash(value: string): string {
  return value.length > 8 ? value.slice(0, 8) : value;
}

/** Remove the `[CEI-…]` tag when the ticket is already shown as a subtitle. */
export function stripTicketTag(subject: string): string {
  return subject.replace(TICKET_TAG, "").trim();
}
