import { describe, expect, it } from "vitest";

import {
  formatBytes,
  formatCalendarDate,
  formatConfidenceInterval,
  formatDate,
  formatDateTime,
  formatDuration,
  formatLatency,
  formatPercent,
  formatClock,
  formatRelativeDay,
  shortHash,
  shortId,
  stripTicketTag,
} from "@/lib/format";

describe("shared formatters (DESIGN §10)", () => {
  it("formats clinic date-times without seconds or a.m./p.m.", () => {
    expect(formatDateTime("2026-12-01T09:05:10-05:00")).toBe("1 dic 2026, 09:05");
    expect(formatDate("2026-12-01T09:05:10-05:00")).toBe("1 dic 2026");
    expect(formatCalendarDate("1990-03-15")).toBe("15 mar 1990");
    expect(formatDateTime(null)).toBe("—");
    expect(formatDateTime("not-a-date")).toBe("—");
  });

  it("uses time-only for today and the canonical date-time for older rows", () => {
    expect(formatClock("2026-12-01T09:05:10-05:00")).toBe("09:05");
    const now = new Date("2026-12-01T09:00:00-05:00");
    expect(formatRelativeDay("2026-12-01T14:30:00-05:00", now)).toBe("14:30");
    expect(formatRelativeDay("2026-11-30T14:30:00-05:00", now)).toBe(
      "30 nov 2026, 14:30",
    );
  });

  it("strips repeated ticket tags from a subject", () => {
    expect(stripTicketTag("Re: Consulta [CEI-2026-000001] [CEI-2026-000001]")).toBe(
      "Re: Consulta",
    );
  });

  it("formats percentages with a comma and a non-breaking space", () => {
    expect(formatPercent(0.762)).toBe("76,2\u00a0%");
    expect(formatPercent(1)).toBe("100,0\u00a0%");
    expect(formatConfidenceInterval(0.67, 0.82)).toBe("IC 95\u00a0%: 0,67–0,82");
  });

  it("formats durations per DESIGN §9 with one unit family", () => {
    expect(formatDuration(420)).toBe("<1 s");
    expect(formatDuration(12_000)).toBe("12 s");
    expect(formatDuration(245_000)).toBe("4 min 05 s");
    expect(formatDuration(8_100_000)).toBe("2 h 15 min");
    expect(formatDuration(null)).toBe("—");
  });

  it("formats latencies with exactly one unit", () => {
    expect(formatLatency(420)).toBe("420 ms");
    expect(formatLatency(1900)).toBe("1,9 s");
    expect(formatLatency(null)).toBe("—");
  });

  it("formats bytes with Spanish decimal separators", () => {
    expect(formatBytes(900)).toBe("900 B");
    expect(formatBytes(2048)).toBe("2 KB");
    expect(formatBytes(1_572_864)).toBe("1,5 MB");
  });

  it("shortens UUIDs and hashes to eight characters", () => {
    expect(shortId("abcdef12-1234-1234-1234-123456789abc")).toBe("abcdef12");
    expect(shortId("CEI-2026-000001")).toBe("CEI-2026-000001");
    expect(shortHash("0123456789abcdef0123456789abcdef")).toBe("01234567");
  });
});
