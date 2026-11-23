import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useEffect } from "react";
import type { ReactNode } from "react";

import { IconButton } from "@/components/IconButton";
import { useT } from "@/i18n/useT";


export interface DrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
}

export function Drawer({ open, onOpenChange, title, children, footer }: DrawerProps) {
  const t = useT();

  useEffect(() => {
    if (!open) {
      return;
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onOpenChange(false);
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onOpenChange]);

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <DialogPrimitive.Content className="fixed right-0 top-0 z-50 flex h-full w-[480px] max-w-[100vw] flex-col border-l border-border bg-surface shadow-[var(--shadow-2)]">
          <header className="flex h-14 items-center justify-between gap-3 border-b border-border px-4">
            <DialogPrimitive.Title className="text-h3 text-text">{title}</DialogPrimitive.Title>
            <DialogPrimitive.Close asChild>
              <IconButton icon={<X size={16} strokeWidth={1.5} />} label={t("common.close")} />
            </DialogPrimitive.Close>
          </header>
          <div className="min-h-0 flex-1 overflow-auto p-4 scrollbar-thin">{children}</div>
          {footer ? (
            <footer className="flex items-center justify-end gap-2 border-t border-border px-4 py-3">
              {footer}
            </footer>
          ) : null}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
