import type { BadgeVariant } from "@/components/Badge";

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
