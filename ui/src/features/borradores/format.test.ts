import { describe, expect, it } from "vitest";

import { formatMomentShort } from "@/features/borradores/format";

describe("draft formatters", () => {
  it("renders a compact queue date without the year or long month name", () => {
    expect(formatMomentShort("2026-12-01T09:05:10-05:00")).toBe("1 dic, 09:05");
  });

  it("falls back to a dash for missing or invalid dates", () => {
    expect(formatMomentShort(null)).toBe("—");
    expect(formatMomentShort("not-a-date")).toBe("—");
  });
});
