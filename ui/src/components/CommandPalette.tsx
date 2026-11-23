import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import type { ReactNode } from "react";

import { cn } from "@/components/cn";
import { useT } from "@/i18n/useT";

export interface PaletteItem {
  key: string;
  label: string;
  hint?: string;
  icon?: ReactNode;
  group?: string;
  onSelect: () => void;
}

export interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  items: PaletteItem[];
}

export function CommandPalette({ open, onOpenChange, items }: CommandPaletteProps) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) {
      return items;
    }
    return items.filter((item) => item.label.toLowerCase().includes(needle));
  }, [items, query]);

  function choose(item: PaletteItem | undefined) {
    if (!item) {
      return;
    }
    onOpenChange(false);
    item.onSelect();
  }

  const active = Math.min(index, Math.max(0, filtered.length - 1));

  function handleOpenChange(next: boolean) {
    if (!next) {
      setQuery("");
      setIndex(0);
    }
    onOpenChange(next);
  }

  return (
    <DialogPrimitive.Root open={open} onOpenChange={handleOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/30" />
        <DialogPrimitive.Content
          className="fixed left-1/2 top-[15vh] z-50 w-[calc(100vw-32px)] max-w-[560px] -translate-x-1/2 overflow-hidden rounded-[16px] border border-border bg-surface shadow-[var(--shadow-2)]"
          aria-describedby={undefined}
        >
          <DialogPrimitive.Title className="sr-only">{t("palette.title")}</DialogPrimitive.Title>
          <div className="flex items-center gap-2 border-b border-border px-4">
            <Search size={16} strokeWidth={1.5} aria-hidden className="text-text-muted" />
            <input
              autoFocus
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setIndex(0);
              }}
              onKeyDown={(event) => {
                if (event.key === "ArrowDown") {
                  event.preventDefault();
                  setIndex((value) => Math.min(filtered.length - 1, value + 1));
                } else if (event.key === "ArrowUp") {
                  event.preventDefault();
                  setIndex((value) => Math.max(0, value - 1));
                } else if (event.key === "Enter") {
                  event.preventDefault();
                  choose(filtered[active]);
                }
              }}
              placeholder={t("palette.placeholder")}
              aria-label={t("palette.placeholder")}
              className="h-12 w-full border-0 bg-transparent text-small text-text outline-none placeholder:text-text-subtle"
            />
          </div>
          <ul role="listbox" aria-label={t("palette.title")} className="max-h-[320px] overflow-auto p-2 scrollbar-thin">
            {filtered.length === 0 ? (
              <li className="px-3 py-6 text-center text-small text-text-muted">
                {t("palette.empty")}
              </li>
            ) : (
              filtered.map((item, itemIndex) => (
                <li key={item.key}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={itemIndex === active}
                    onMouseEnter={() => setIndex(itemIndex)}
                    onClick={() => choose(item)}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-[6px] px-3 py-2 text-left text-small text-text",
                      itemIndex === active ? "bg-accent-soft text-accent" : "hover:bg-surface-2",
                    )}
                  >
                    {item.icon}
                    <span className="flex-1">{item.label}</span>
                    {item.hint ? <span className="text-caption text-text-muted">{item.hint}</span> : null}
                  </button>
                </li>
              ))
            )}
          </ul>
          <div className="border-t border-border px-4 py-2 text-caption text-text-muted">
            {t("palette.hint")}
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
