import { Check, Copy } from "lucide-react";
import { useState } from "react";

import { Tooltip } from "@/components/Tooltip";
import { cn } from "@/components/cn";
import { useT } from "@/i18n/useT";
import { shortHash, shortId } from "@/lib/format";

export interface ShortIdProps {
  /** Full identifier or hash; only the first eight characters are visible. */
  value: string;
  /** Hashes are truncated even when they are not UUID-shaped. */
  kind?: "id" | "hash";
  className?: string;
}

/**
 * DESIGN §10 IDs: eight visible characters in monospace, the full value in a
 * tooltip and a copy action. Clicks never bubble to a table row.
 */
export function ShortId({ value, kind = "id", className }: ShortIdProps) {
  const t = useT();
  const [copied, setCopied] = useState(false);

  async function copy(event: React.MouseEvent<HTMLButtonElement>) {
    event.preventDefault();
    event.stopPropagation();
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard access can be denied; the tooltip still shows the value.
    }
  }

  return (
    <span className={cn("inline-flex min-w-0 items-center gap-1", className)}>
      <Tooltip content={value}>
        <code className="truncate font-mono text-[11px] leading-4 text-text-subtle">
          {kind === "hash" ? shortHash(value) : shortId(value)}
        </code>
      </Tooltip>
      <button
        type="button"
        aria-label={t("common.copyId")}
        title={t("common.copyId")}
        onClick={(event) => {
          void copy(event);
        }}
        className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] text-text-subtle transition-colors hover:bg-surface-2 hover:text-text focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
      >
        {copied ? (
          <Check size={11} strokeWidth={2} aria-hidden />
        ) : (
          <Copy size={11} strokeWidth={1.5} aria-hidden />
        )}
      </button>
    </span>
  );
}
