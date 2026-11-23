import type { ReactNode } from "react";

import { cn } from "@/components/cn";

export interface CardProps {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  padded?: boolean;
}

export function Card({ title, action, children, className, padded = true }: CardProps) {
  return (
    <section
      className={cn(
        "rounded-[10px] border border-border bg-surface shadow-[var(--shadow-1)]",
        className,
      )}
    >
      {title || action ? (
        <header className="flex min-h-11 items-center justify-between gap-3 border-b border-border px-4 py-2">
          {title ? <h3 className="text-h3 text-text">{title}</h3> : <span />}
          {action ? <div className="flex items-center gap-2">{action}</div> : null}
        </header>
      ) : null}
      <div className={cn(padded && "p-4")}>{children}</div>
    </section>
  );
}
