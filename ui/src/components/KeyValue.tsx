import type { ReactNode } from "react";

import { cn } from "@/components/cn";

export interface KeyValueItem {
  key: string;
  label: string;
  value: ReactNode;
  mono?: boolean;
}

export function KeyValue({ items, className }: { items: KeyValueItem[]; className?: string }) {
  return (
    <dl className={cn("grid grid-cols-[minmax(120px,auto)_1fr] gap-x-4 gap-y-2", className)}>
      {items.map((item) => (
        <div key={item.key} className="contents">
          <dt className="text-caption text-text-muted">{item.label}</dt>
          <dd className={cn("min-w-0 break-words text-small text-text", item.mono && "font-mono")}>
            {item.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
