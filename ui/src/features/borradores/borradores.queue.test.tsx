import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { TooltipProvider } from "@/components/Tooltip";
import { BorradoresPage } from "@/features/borradores/BorradoresPage";
import { makeDraftDetail, makeDraftSummary, ME } from "@/features/bandeja/testFixtures";
import { installApi, json, problem, urlPath } from "@/test/api";

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{location.pathname}</output>;
}

function renderRoutes(entry: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[entry]}>
        <TooltipProvider>
          <ToastProvider>
            <Routes>
              <Route path="/borradores" element={<BorradoresPage />} />
              <Route path="/simulador" element={<p>simulator route</p>} />
            </Routes>
            <LocationProbe />
          </ToastProvider>
        </TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const SUMMARY = makeDraftSummary();

describe("Borradores queue", () => {
  it("renders risk, ticket, sender, intent, SLA and status columns", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") return json({ items: [SUMMARY], next_cursor: null });
      return undefined;
    });
    renderRoutes("/borradores");

    expect(await screen.findByText("Re: Consulta de precio de limpieza")).toBeInTheDocument();
    const ticket = screen.getByText("CEI-2026-000001");
    expect(ticket).toBeInTheDocument();
    expect(ticket).toHaveClass("whitespace-nowrap");
    expect(screen.getByText("1 dic 2026, 09:05")).toBeInTheDocument();
    expect(screen.getByText("andrea@example.com")).toBeInTheDocument();
    expect(screen.getByText("Precios")).toBeInTheDocument();
    expect(screen.getByText("Pendiente")).toBeInTheDocument();
    expect(screen.getByText(/En plazo/)).toBeInTheDocument();
    expect(screen.getByText("Riesgo bajo")).toBeInTheDocument();
  });

  it("filters risky drafts client-side within pending and keeps the API status", async () => {
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") {
        return json({
          items: [
            makeDraftSummary({ id: "d-low", subject: "Sin riesgo" }),
            makeDraftSummary({
              id: "d-high",
              subject: "Borrador con riesgo",
              flags: ["injection_visible"],
              flag_labels: ["Inyección visible"],
              risk_level: "high",
            }),
          ],
          next_cursor: null,
        });
      }
      return undefined;
    });
    renderRoutes("/borradores");

    expect(await screen.findByText("Sin riesgo")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Con riesgo" }));
    expect(screen.queryByText("Sin riesgo")).not.toBeInTheDocument();
    expect(screen.getByText("Borrador con riesgo")).toBeInTheDocument();
    expect(calls.some((call) => call.url.includes("status=pending"))).toBe(true);
  });

  it("filters edited drafts by operator revision count and sent by status", async () => {
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") {
        const status = new URL(url, "http://localhost").searchParams.get("status");
        return json({
          items:
            status === "sent"
              ? [makeDraftSummary({ id: "d-sent", status: "sent", subject: "Ya enviado" })]
              : [
                  makeDraftSummary({ id: "d-0", subject: "Original" }),
                  makeDraftSummary({ id: "d-1", subject: "Editado", revision_count: 2 }),
                ],
          next_cursor: null,
        });
      }
      return undefined;
    });
    renderRoutes("/borradores");

    expect(await screen.findByText("Original")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Editados" }));
    expect(screen.queryByText("Original")).not.toBeInTheDocument();
    expect(screen.getByText("Editado")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Enviados" }));
    expect(await screen.findByText("Ya enviado")).toBeInTheDocument();
    expect(calls.some((call) => call.url.includes("status=sent"))).toBe(true);
  });

  it("sorts rows by SLA due date with missing deadlines last", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") {
        return json({
          items: [
            makeDraftSummary({ id: "late", ticket: "CEI-2026-000003", sla_due_at: "2026-12-01T12:00:00-05:00" }),
            makeDraftSummary({ id: "none", ticket: "CEI-2026-000004", sla_due_at: null, sla_state: null }),
            makeDraftSummary({ id: "early", ticket: "CEI-2026-000002", sla_due_at: "2026-12-01T10:00:00-05:00" }),
          ],
          next_cursor: null,
        });
      }
      return undefined;
    });
    renderRoutes("/borradores");

    await screen.findByText("CEI-2026-000002");
    const rows = screen.getAllByRole("row").slice(1);
    expect(within(rows[0]!).getByText("CEI-2026-000002")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("CEI-2026-000003")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("CEI-2026-000004")).toBeInTheDocument();
  });

  it("supports j/k selection and Enter opens the editor", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") {
        return json({
          items: [
            makeDraftSummary({ id: "d-1", subject: "Primero" }),
            makeDraftSummary({ id: "d-2", subject: "Segundo" }),
          ],
          next_cursor: null,
        });
      }
      if (path === "/api/v1/drafts/d-1") return json(makeDraftDetail({ id: "d-1" }));
      return undefined;
    });
    renderRoutes("/borradores");

    await screen.findByText("Primero");
    fireEvent.keyDown(window, { key: "j" });
    fireEvent.keyDown(window, { key: "Enter" });
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent("/borradores/d-1"),
    );
  });

  it("shows the empty queue state with a primary action", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") return json({ items: [], next_cursor: null });
      return undefined;
    });
    renderRoutes("/borradores");

    expect(await screen.findByText("No hay borradores pendientes")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Abrir el simulador" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/simulador");
  });

  it("renders an error banner with a working retry", async () => {
    let attempts = 0;
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") {
        attempts += 1;
        return attempts === 1
          ? problem(500, "server_error")
          : json({ items: [SUMMARY], next_cursor: null });
      }
      return undefined;
    });
    renderRoutes("/borradores");

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Re: Consulta de precio de limpieza")).toBeInTheDocument();
  });

  it("renders skeletons while the queue is loading", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => undefined)),
    );
    renderRoutes("/borradores");
    expect(await screen.findAllByTestId("skeleton")).not.toHaveLength(0);
  });

  it("sends the search term to the queue endpoint", async () => {
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts") return json({ items: [SUMMARY], next_cursor: null });
      return undefined;
    });
    renderRoutes("/borradores");

    await screen.findByText("Re: Consulta de precio de limpieza");
    await userEvent.type(screen.getByLabelText("Buscar"), "andrea");
    await waitFor(() =>
      expect(calls.some((call) => call.url.includes("q=andrea"))).toBe(true),
    );
  });
});
