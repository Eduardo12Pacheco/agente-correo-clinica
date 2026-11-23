import type { BadgeVariant } from "@/components/Badge";

const DATE_FORMAT = new Intl.DateTimeFormat("es-EC", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "America/Guayaquil",
});

export function formatMoment(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : DATE_FORMAT.format(date);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  return new Intl.DateTimeFormat("es-EC", {
    dateStyle: "medium",
    timeZone: "America/Guayaquil",
  }).format(date);
}

const STATUS_VARIANTS: Record<string, BadgeVariant> = {
  pending: "warning",
  sent: "success",
  rejected: "neutral",
  failed: "danger",
  superseded: "info",
};

export function draftStatusVariant(status: string): BadgeVariant {
  return STATUS_VARIANTS[status] ?? "neutral";
}
