import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { ReactElement } from "react";

import { ToastProvider } from "@/components/Toast";
import { TooltipProvider } from "@/components/Tooltip";

export function renderWithProviders(ui: ReactElement) {
  return render(
    <MemoryRouter>
      <TooltipProvider>
        <ToastProvider>{ui}</ToastProvider>
      </TooltipProvider>
    </MemoryRouter>,
  );
}

export function mockMedia(matches: Record<string, boolean>): void {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: (query: string) => ({
      matches: matches[query] ?? false,
      media: query,
      onchange: null,
      addListener: () => undefined,
      removeListener: () => undefined,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => false,
    }),
  });
}
