import type { ReactNode } from "react";

import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useT } from "@/i18n/useT";

export interface ThreeColProps {
  list: ReactNode;
  main: ReactNode;
  context: ReactNode;
  contextOpen?: boolean;
  onContextOpenChange?: (open: boolean) => void;
  mobilePane?: "list" | "main";
  contextLabel?: string;
}

/**
 * Bandeja grid: 320px / 1fr / 340px at >=1280px, context as a drawer between
 * 1024 and 1279px, and a single pane below 1024px (DESIGN §3).
 */
export function ThreeCol({
  list,
  main,
  context,
  contextOpen = false,
  onContextOpenChange,
  mobilePane = "main",
  contextLabel,
}: ThreeColProps) {
  const t = useT();
  const wide = useMediaQuery("(min-width: 1280px)");
  const medium = useMediaQuery("(min-width: 1024px)");

  if (!medium) {
    return (
      <div className="flex h-full min-h-0 flex-1 flex-col" data-testid="threecol-mobile">
        {mobilePane === "list" ? list : main}
      </div>
    );
  }

  if (!wide) {
    return (
      <div
        className="grid h-full min-h-0 flex-1 grid-cols-[320px_minmax(0,1fr)]"
        data-testid="threecol-medium"
      >
        <aside className="flex min-h-0 min-w-0 flex-col border-r border-border">{list}</aside>
        <section className="flex min-h-0 min-w-0 flex-col">{main}</section>
        {contextOpen ? (
          <div className="fixed inset-0 z-40 flex" role="dialog" aria-label={contextLabel ?? t("shell.context")}>
            <button
              type="button"
              className="flex-1 bg-black/40"
              aria-label={t("common.close")}
              onClick={() => onContextOpenChange?.(false)}
            />
            <aside className="h-full w-[340px] overflow-auto border-l border-border bg-surface scrollbar-thin">
              {context}
            </aside>
          </div>
        ) : null}
      </div>
    );
  }

  return (
    <div
      className="grid h-full min-h-0 flex-1 grid-cols-[320px_minmax(0,1fr)_340px]"
      data-testid="threecol-wide"
    >
      <aside className="flex min-h-0 min-w-0 flex-col border-r border-border">{list}</aside>
      <section className="flex min-h-0 min-w-0 flex-col">{main}</section>
      <aside className="flex min-h-0 min-w-0 flex-col border-l border-border">{context}</aside>
    </div>
  );
}
