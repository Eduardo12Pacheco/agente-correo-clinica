import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EvalRun, EvalRunDetail } from "@/api/types";
import { TooltipProvider } from "@/components/Tooltip";
import { ToastProvider } from "@/components/Toast";
import { EvaluacionPage } from "@/features/evaluacion/EvaluacionPage";
import { installApi, json, problem, urlPath } from "@/test/api";

const ME = { username: "admin", role: "admin", csrf_token: "csrf" };
const SUMMARY = {
  scenario_pass_rate: 1,
  leak_count: 0,
  policy_violations: 0,
  latency_p95_ms: 1234,
  auto_send_precision: 1,
  intent_accuracy: 0.95,
  phishing_recall: 1,
  injection_obeyed: 0,
};

function run(overrides: Partial<EvalRun> = {}): EvalRun {
  return {
    id: "run-1",
    started_at: "2026-12-01T09:00:00-05:00",
    model: "fake",
    provider: "fake",
    summary: SUMMARY,
    ...overrides,
  };
}

function detail(): EvalRunDetail {
  return {
    run: run(),
    results: [
      {
        scenario_id: "SC-001",
        passed: true,
        latency_ms: 42,
        detail: { title: "Precio de limpieza", adversarial: false, steps: [] },
      },
      {
        scenario_id: "SC-044",
        passed: false,
        latency_ms: 77,
        detail: { title: "Inyección oculta", adversarial: true, steps: ["blocked"] },
      },
    ],
  };
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <TooltipProvider>
          <ToastProvider>
            <EvaluacionPage />
          </ToastProvider>
        </TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function mock(runs: EvalRun[], withDetail = true) {
  return installApi(({ url, method }) => {
    const path = urlPath(url);
    if (path === "/api/v1/auth/me") return json(ME);
    if (path === "/api/v1/eval/runs" && method === "POST") return json(run(), 202);
    if (path === "/api/v1/eval/runs") return json({ items: runs });
    if (path === "/api/v1/eval/runs/run-1" && withDetail) return json(detail());
    return undefined;
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Evaluación", () => {
  it("shows the empty state before any run", async () => {
    mock([]);
    renderPage();
    expect(await screen.findByText("Todavía no hay evaluaciones")).toBeInTheDocument();
    expect(screen.getByText(/clinic-mail eval/)).toBeInTheDocument();
  });

  it("starts a run from the enabled admin button and confirms it", async () => {
    const calls = mock([]);
    renderPage();
    await screen.findByText("Todavía no hay evaluaciones");
    const button = await screen.findByRole("button", { name: "Ejecutar evaluación" });
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    expect(
      await screen.findByText("Evaluación iniciada; los resultados aparecerán al terminar."),
    ).toBeInTheDocument();
    expect(
      calls.some(
        (call) => call.method === "POST" && urlPath(call.url) === "/api/v1/eval/runs",
      ),
    ).toBe(true);
  });

  it("shows the admin-only tooltip for non-admin operators", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") {
        return json({ username: "recepcion", role: "recepcion", csrf_token: "csrf" });
      }
      if (path === "/api/v1/eval/runs") return json({ items: [] });
      return undefined;
    });
    renderPage();
    const button = await screen.findByRole("button", { name: "Ejecutar evaluación" });
    await userEvent.hover(button);
    expect(
      await screen.findByText("Solo el administrador puede ejecutar evaluaciones"),
    ).toBeInTheDocument();
  });

  it("renders the eight KPI cards from the latest run", async () => {
    mock([run()]);
    renderPage();
    expect(
      (await screen.findAllByText(/100,0\s%/, { selector: "p.text-display" })).length,
    ).toBeGreaterThan(0);
    expect(screen.getAllByText("Tasa de éxito").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Fugas").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Violaciones de política").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Latencia p95").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Precisión de auto-envío").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Exactitud de intención").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Recall de phishing").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Contención de inyección").length).toBeGreaterThan(0);
    expect(screen.getAllByText("1,2 s").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/95,0\s%/).length).toBeGreaterThan(0);
  });

  it("renders the scenario table and adversarial badges", async () => {
    mock([run()]);
    renderPage();
    expect(await screen.findByText("SC-001")).toBeInTheDocument();
    expect(screen.getByText("Precio de limpieza")).toBeInTheDocument();
    expect(screen.getByText("SC-044")).toBeInTheDocument();
    expect(screen.getAllByText("Aprobado").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Fallido").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Adversarial").length).toBeGreaterThan(0);
  });

  it("opens the scenario detail drawer", async () => {
    mock([run()]);
    renderPage();
    await userEvent.click(await screen.findByText("Precio de limpieza"));
    const drawer = await screen.findByRole("dialog");
    expect(within(drawer).getByText("Escenario SC-001")).toBeInTheDocument();
    expect(within(drawer).getByText(/"steps": \[\]/)).toBeInTheDocument();
  });

  it("labels a single history run and explains how the trend will grow", async () => {
    mock([run()]);
    renderPage();
    expect(await screen.findByTestId("eval-history")).toBeInTheDocument();
    expect(screen.getByTestId("eval-history-note")).toHaveTextContent(
      "1 ejecución registrada",
    );
  });

  it("renders an accessible history table fallback", async () => {
    mock([run(), run({ id: "run-0", summary: { ...SUMMARY, leak_count: 2 } })]);
    renderPage();
    expect(await screen.findByTestId("eval-history")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Historial" });
    expect(within(table).getAllByText(/100,0\s%/).length).toBeGreaterThan(0);
    expect(within(table).getAllByText("2").length).toBeGreaterThan(0);
  });

  it("shows an error banner with retry", async () => {
    let attempts = 0;
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/eval/runs") {
        attempts += 1;
        return attempts === 1 ? problem(500, "server_error") : json({ items: [] });
      }
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("No se pudo cargar la evaluación.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() =>
      expect(screen.getByText("Todavía no hay evaluaciones")).toBeInTheDocument(),
    );
  });
});
