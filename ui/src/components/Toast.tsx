import * as ToastPrimitive from "@radix-ui/react-toast";
import { X } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { cn } from "@/components/cn";
import { IconButton } from "@/components/IconButton";
import { useT } from "@/i18n/useT";

export interface ToastMessage {
  id: number;
  text: string;
  variant?: "default" | "danger";
}

interface ToastContextValue {
  show: (text: string, variant?: "default" | "danger") => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const t = useT();
  const [messages, setMessages] = useState<ToastMessage[]>([]);
  const nextId = useRef(1);

  const show = useCallback((text: string, variant: "default" | "danger" = "default") => {
    const id = nextId.current++;
    setMessages((current) => [...current.slice(-2), { id, text, variant }]);
  }, []);

  const value = useMemo(() => ({ show }), [show]);

  return (
    <ToastContext.Provider value={value}>
      <ToastPrimitive.Provider duration={4000} swipeDirection="right">
        {children}
        {messages.map((message) => (
          <ToastPrimitive.Root
            key={message.id}
            open
            onOpenChange={(open) => {
              if (!open) {
                setMessages((current) => current.filter((item) => item.id !== message.id));
              }
            }}
            className={cn(
              "flex items-center gap-3 rounded-[10px] border border-border bg-surface px-4 py-3 shadow-[var(--shadow-2)]",
              message.variant === "danger" && "border-danger/40 bg-danger-soft text-danger-fg",
            )}
          >
            <ToastPrimitive.Description className="text-small">
              {message.text}
            </ToastPrimitive.Description>
            <ToastPrimitive.Close asChild>
              <IconButton icon={<X size={14} strokeWidth={1.5} />} label={t("common.close")} />
            </ToastPrimitive.Close>
          </ToastPrimitive.Root>
        ))}
        <ToastPrimitive.Viewport className="fixed bottom-4 right-4 z-[60] flex w-[360px] max-w-[calc(100vw-32px)] flex-col gap-2" />
      </ToastPrimitive.Provider>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext);
  if (!context) {
    return { show: () => undefined };
  }
  return context;
}
