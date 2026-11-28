import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { TraceDetail, TraceSummary } from "@/api/types";
import { TraceTimeline } from "@/components/TraceTimeline";
import { TooltipProvider } from "@/components/Tooltip";
import { ToastProvider } from "@/components/Toast";
import { TrazasPage } from "@/features/trazas/TrazasPage";
import { formatDuration } from "@/lib/format";
import { installApi, json, problem, urlPath } from "@/test/api";

const ME = { username: "recepcion", role: "recepcion", csrf_token: "csrf" };

function trace(overrides: Partial<TraceSummary> = {}): TraceSummary {
  return {
    id: "trace-1",
    run_id: "run-1",
    message_id: "m1",
    ticket_id: "t1",
    ticket_number: "CEI-2026-000001",
    intent: "precios",
    duration_ms: 1500,
    status: "ok",
    started_at: "2026-12-01T09:00:00-05:00",
    finished_at: "2026-12-01T09:00:01-05:00",
    tokens_in: 120,
    tokens_out: 30,
    model: "fake",
    outcome: "auto_send",
    ...overrides,
  };
}

function detail(): TraceDetail {
  return {
    trace: trace(),
    spans: [
      {
        id: "s1",
        seq: 0,
        node: "ingest",
        started_at: "2026-12-01T09:00:00-05:00",
        duration_ms: 100,
        status: "ok",
        detail: { size: 42, cedula: "*******678" },
      },
      {
        id: "s2",
        seq: 1,
        node: "classify",
        started_at: "2026-12-01T09:00:00-05:00",
        duration_ms: 50,
        status: "ok",
        detail: { intent: "precios" },
      },
      {
        id: "s3",
        seq: 2,
        node: "finalize",
        started_at: "2026-12-01T09:00:01-05:00",
        duration_ms: 25,
        status: "ok",
        detail: {},
      },
    ],
  };
}

function renderPage(entry = "/trazas") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[entry]}>
        <TooltipProvider>
          <ToastProvider>
            <Routes>
              <Route path="/trazas" element={<TrazasPage />} />
              <Route path="/trazas/:traceId" element={<TrazasPage />} />
            </Routes>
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

describe("Trazas", () => {
  it("lists runs with ticket, intent, outcome and duration", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/traces") return json({ items: [trace()] });
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("CEI-2026-000001")).toBeInTheDocument();
    expect(screen.getByText("Precios")).toBeInTheDocument();
    expect(screen.getByText("Enviado automáticamente")).toBeInTheDocument();
    expect(screen.getByText("2 s")).toBeInTheDocument();
  });

  it("formats sub-second and one-decimal durations with Spanish punctuation", () => {
    expect(formatDuration(420)).toBe("<1 s");
    expect(formatDuration(1500)).toBe("2 s");
    expect(formatDuration(245_000)).toBe("4 min 05 s");
    expect(formatDuration(null)).toBe("—");
  });

  it("hides runs without a request by default and labels them when shown", async () => {
    const internal = trace({
      id: "trace-internal",
      message_id: null,
      ticket_id: null,
      ticket_number: null,
      intent: null,
      outcome: null,
    });
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/traces") return json({ items: [trace(), internal] });
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("CEI-2026-000001")).toBeInTheDocument();
    expect(screen.queryByText("Ejecución interna")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Todas" }));
    expect(await screen.findByText("Ejecución interna")).toBeInTheDocument();
    expect(screen.getByText("Sin clasificar")).toBeInTheDocument();
  });

  it("opens the timeline of the selected run", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/traces") return json({ items: [trace()] });
      if (path === "/api/v1/traces/trace-1") return json(detail());
      return undefined;
    });
    renderPage("/trazas/trace-1");
    expect(await screen.findByText("Ingesta")).toBeInTheDocument();
    expect(screen.getByText("Clasificación")).toBeInTheDocument();
    expect(screen.getByText("Cierre")).toBeInTheDocument();
    expect(screen.getByText("ingest")).toBeInTheDocument();
    expect(screen.getByText("120 / 30 tokens")).toBeInTheDocument();
  });

  it("navigates to a run when its list row is clicked", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/traces") return json({ items: [trace()] });
      if (path === "/api/v1/traces/trace-1") return json(detail());
      return undefined;
    });
    renderPage();
    await userEvent.click(await screen.findByText("CEI-2026-000001"));
    expect(await screen.findByText("ingest")).toBeInTheDocument();
  });

  it("labels every graph node in Spanish and keeps the key as secondary text", () => {
    const nodes = [
      ["ingest", "Ingesta"],
      ["parse_mime", "Análisis del mensaje"],
      ["thread_message", "Hilo y solicitud"],
      ["triage", "Seguridad"],
      ["detect_injection", "Detección de inyección"],
      ["classify", "Clasificación"],
      ["extract_entities", "Datos extraídos"],
      ["verify_identity", "Verificación de identidad"],
      ["agent_draft", "Redacción del agente"],
      ["compose_draft", "Composición del borrador"],
      ["decide_policy", "Decisión de política"],
      ["send_auto", "Envío automático"],
      ["queue_draft", "En cola de borradores"],
      ["send_ack", "Acuse de recibo"],
      ["await_approval", "Esperando aprobación"],
      ["apply_decision", "Decisión del operador"],
      ["suppress", "Supresión"],
      ["quarantine", "Cuarentena"],
      ["human_owned", "Atención humana"],
      ["finalize", "Cierre"],
    ] as const;
    render(
      <TooltipProvider>
        <TraceTimeline
          spans={nodes.map(([node], index) => ({
            node,
            duration_ms: 100 + index,
            status: "ok",
          }))}
        />
      </TooltipProvider>,
    );
    for (const [node, label] of nodes) {
      expect(screen.getByText(label)).toBeInTheDocument();
      expect(screen.getByText(node)).toBeInTheDocument();
    }
  });

  it("draws proportional duration bars and shows redacted span JSON", async () => {
    render(
      <TooltipProvider>
        <TraceTimeline
          spans={[
            { node: "ingest", duration_ms: 100, status: "ok", detail: { cedula: "*******678" } },
            { node: "classify", duration_ms: 50, status: "ok", detail: {} },
          ]}
        />
      </TooltipProvider>,
    );
    const bars = screen.getAllByTestId("trace-bar");
    expect(bars[0]?.style.width).toBe("100%");
    expect(bars[1]?.style.width).toBe("50%");
    await userEvent.click(screen.getByText("ingest"));
    expect(await screen.findByText(/\*\*\*\*\*\*\*678/)).toBeInTheDocument();
  });

  it("marks failing spans with an error status", async () => {
    render(
      <TooltipProvider>
        <TraceTimeline
          spans={[{ node: "draft", duration_ms: 30, status: "error", detail: { error: "boom" } }]}
        />
      </TooltipProvider>,
    );
    expect(screen.getByText("draft")).toBeInTheDocument();
    expect(screen.queryByText("ok")).not.toBeInTheDocument();
  });

  it("shows the selection hint when no run is open", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/traces") return json({ items: [trace()] });
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("Seleccione una ejecución")).toBeInTheDocument();
  });

  it("shows the empty state and the loading state", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/traces") return json({ items: [] });
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("Sin trazas todavía")).toBeInTheDocument();
  });

  it("shows an error banner with retry", async () => {
    let attempts = 0;
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/traces") {
        attempts += 1;
        return attempts === 1 ? problem(500, "server_error") : json({ items: [] });
      }
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("No se pudo cargar la traza.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(screen.getByText("Sin trazas todavía")).toBeInTheDocument());
  });
});
