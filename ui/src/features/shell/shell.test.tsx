import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthGate } from "@/features/shell/AuthGate";
import { AppShell } from "@/features/shell/AppShell";
import { TooltipProvider } from "@/components/Tooltip";

const ME = { username: "recepcion", role: "recepcion", csrf_token: "csrf-token" };
const STATUS = {
  model: { ok: true, provider: "fake", model: "fake", detail: "deterministic" },
  mailbox: { account_id: "sim", connected: true, mode: "simulator", last_ok_at: null, last_error: null },
  counters: { pending_drafts: 0, at_risk: 0, breached: 0 },
  demo: true,
  clock: "2026-12-01T09:00:00-05:00",
  version: "0.1.0",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockApi(meStatus = 200): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return jsonResponse(meStatus === 200 ? ME : { detail: "unauthorized" }, meStatus);
      }
      if (url.endsWith("/status")) {
        return jsonResponse(STATUS);
      }
      return jsonResponse({ detail: "not found" }, 404);
    }),
  );
}

function renderShell(initial = "/bandeja") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <MemoryRouter initialEntries={[initial]}>
          <Routes>
            <Route path="/" element={<AppShell />}>
              <Route path="bandeja" element={<div>Bandeja screen</div>} />
              <Route path="borradores" element={<div>Borradores screen</div>} />
              <Route path="ajustes" element={<div>Ajustes screen</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </TooltipProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.documentElement.removeAttribute("data-theme");
  window.localStorage.clear();
});

describe("AuthGate", () => {
  it("redirects to the login page without a session", async () => {
    mockApi(401);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/bandeja"]}>
          <Routes>
            <Route path="/login" element={<div>Login screen</div>} />
            <Route
              path="/bandeja"
              element={
                <AuthGate>
                  <div>Privado</div>
                </AuthGate>
              }
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Login screen")).toBeInTheDocument();
  });
});

describe("AppShell", () => {
  it("renders the nav rail, top bar and the current screen", async () => {
    mockApi();
    renderShell();
    expect(await screen.findByText("Bandeja screen")).toBeInTheDocument();
    expect(screen.getByText("Ceibo Dental")).toBeInTheDocument();
    expect(screen.getByText("Recepción Correo")).toBeInTheDocument();
    expect(
      screen.getByRole("navigation", { name: "Navegación principal" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Bandeja" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ajustes" })).toBeInTheDocument();
    expect(await screen.findByText("Modelo demo · determinista")).toBeInTheDocument();
    expect(screen.getByText("Demo")).toHaveClass("bg-accent-soft");
  });

  it("starts collapsed and persists the expanded rail", async () => {
    mockApi();
    const first = renderShell();
    await screen.findByText("Bandeja screen");
    expect(screen.queryByText("Bandeja", { exact: true })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Expandir navegación" }));
    expect(await screen.findByText("Bandeja", { exact: true })).toBeInTheDocument();
    expect(window.localStorage.getItem("nav-expanded")).toBe("true");
    expect(screen.getAllByText("Recepción Correo")).toHaveLength(1);
    first.unmount();

    renderShell();
    expect(await screen.findByText("Bandeja", { exact: true })).toBeInTheDocument();
  });

  it("toggles and persists the theme", async () => {
    mockApi();
    renderShell();
    await screen.findByText("Bandeja screen");
    await userEvent.click(screen.getByRole("button", { name: "Cambiar a tema oscuro" }));
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
    expect(window.localStorage.getItem("theme")).toBe("dark");
    await userEvent.click(screen.getByRole("button", { name: "Cambiar a tema claro" }));
    expect(document.documentElement).toHaveAttribute("data-theme", "light");
  });

  it("opens the command palette with Ctrl+K and navigates with Enter", async () => {
    mockApi();
    renderShell();
    await screen.findByText("Bandeja screen");
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const palette = await screen.findByRole("dialog");
    const input = within(palette).getByRole("textbox");
    fireEvent.change(input, { target: { value: "ajustes" } });
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(screen.getByText("Ajustes screen")).toBeInTheDocument());
  });

  it("shows the offline model banner when the model is unavailable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/me")) {
          return jsonResponse(ME);
        }
        return jsonResponse({
          ...STATUS,
          model: { ok: false, provider: "ollama", model: "qwen2.5:7b-instruct", detail: "not pulled" },
        });
      }),
    );
    renderShell();
    expect(await screen.findByText("El modelo no está disponible")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Ajustes/ }).length).toBeGreaterThanOrEqual(2);
  });
});
