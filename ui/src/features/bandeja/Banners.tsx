import { AlertTriangle, Info, ShieldAlert } from "lucide-react";

import type { Banner } from "@/api/types";
import { cn } from "@/components/cn";

const STYLES: Record<Banner["kind"], string> = {
  phishing: "border-danger/40 bg-danger-soft text-danger-fg",
  injection: "border-warning/40 bg-warning-soft text-warning-fg",
  auto_reply: "border-info/40 bg-info-soft text-info-fg",
  quarantine: "border-danger/40 bg-danger-soft text-danger-fg",
};

const ICONS = {
  phishing: ShieldAlert,
  injection: AlertTriangle,
  auto_reply: Info,
  quarantine: ShieldAlert,
} as const;

export function Banners({
  banners,
  direction,
}: {
  banners: Banner[];
  direction?: "in" | "out";
}) {
  if (banners.length === 0) {
    return null;
  }
  return (
    <div className="flex flex-col gap-2">
      {banners.map((banner) => {
        if (direction === "out" && banner.kind === "auto_reply") {
          return (
            <p
              key={`${banner.kind}-${banner.text}`}
              data-testid="outbound-auto-caption"
              className="flex items-center gap-1.5 text-caption text-accent"
            >
              <Info size={12} strokeWidth={1.5} aria-hidden />
              <span>{banner.text}</span>
            </p>
          );
        }
        const Icon = ICONS[banner.kind];
        return (
          <p
            key={`${banner.kind}-${banner.text}`}
            role="note"
            className={cn(
              "flex items-start gap-2 rounded-[6px] border px-3 py-2 text-caption",
              STYLES[banner.kind],
            )}
          >
            <Icon size={14} strokeWidth={1.5} aria-hidden className="mt-0.5 shrink-0" />
            <span>{banner.text}</span>
          </p>
        );
      })}
    </div>
  );
}
