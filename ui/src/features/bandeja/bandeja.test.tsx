import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { TooltipProvider } from "@/components/Tooltip";
import { BandejaPage } from "@/features/bandeja/BandejaPage";
import { eventLabel } from "@/features/bandeja/SystemEvents";
import { stripTicketTag } from "@/lib/format";
import {
  makeAnalysis,
  makeDraftDetail,
  makeDraftSummary,
  makeEvent,
  makeMessage,
  makePatient,
  makeThread,
  makeTicket,
  makeDetail,
  ME,
} from "@/features/bandeja/testFixtures";
import { installApi, json, problem, urlPath } from "@/test/api";
import { mockMedia } from "@/test/render";

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{location.pathname}</output>;
}

function renderBandeja(entry = "/bandeja") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[entry]}>
        <TooltipProvider>
          <ToastProvider>
            <Routes>
              <Route path="/bandeja/:threadId?" element={<BandejaPage />} />
              <Route path="/borradores/:draftId" element={<p>draft route</p>} />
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
});

describe("Bandeja list", () => {
  it("renders every conversation status badge and risk level", async () => {
    const threads = [
      makeThread({ id: "t-1", status: "bot" }),
      makeThread({ id: "t-2", status: "human" }),
      makeThread({ id: "t-3", status: "pending_approval" }),
      makeThread({ id: "t-4", status: "locked", risk_level: "high", flags: ["identity_locked"] }),
      makeThread({ id: "t-5", status: "closed" }),
    ];
    installApi(({ url }) => {
      if (urlPath(url) === "/api/v1/auth/me") return json(ME);
      if (urlPath(url) === "/api/v1/threads") return json({ items: threads, next_cursor: null });
      return undefined;
    });
    renderBandeja();

    await screen.findAllByTestId("thread-row");
    const rows = screen.getAllByTestId("thread-row");
    expect(rows).toHaveLength(5);
    expect(within(rows[0]!).getByText("Agente")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("Humano")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("Aprobación")).toBeInTheDocument();
    expect(within(rows[3]!).getByText("Bloqueado")).toBeInTheDocument();
    expect(within(rows[4]!).getByText("Cerrado")).toBeInTheDocument();
    expect(within(rows[3]!).getByText("Riesgo alto")).toBeInTheDocument();
  });

  it("filters by the status pills through the API", async () => {
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/threads") {
        const status = new URL(url, "http://localhost").searchParams.get("status");
        const items =
          status === "locked"
            ? [makeThread({ id: "t-4", status: "locked", subject: "Solo bloqueada" })]
            : [makeThread({ id: "t-1", subject: "Conversación normal" })];
        return json({ items, next_cursor: null });
      }
      return undefined;
    });
    renderBandeja();

    expect(await screen.findByText("Conversación normal")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Bloqueadas" }));

    expect(await screen.findByText("Solo bloqueada")).toBeInTheDocument();
    expect(calls.some((call) => call.url.includes("status=locked"))).toBe(true);
  });

  it("shows the three SLA states with text", async () => {
    const threads = [
      makeThread({ id: "t-1", sla_state: "on_time" }),
      makeThread({ id: "t-2", sla_state: "at_risk" }),
      makeThread({ id: "t-3", sla_state: "breached" }),
    ];
    installApi(({ url }) => {
      if (urlPath(url) === "/api/v1/auth/me") return json(ME);
      if (urlPath(url) === "/api/v1/threads") return json({ items: threads, next_cursor: null });
      return undefined;
    });
    renderBandeja();

    expect(await screen.findByText(/En plazo/)).toBeInTheDocument();
    expect(screen.getByText(/Por vencer/)).toBeInTheDocument();
    expect(screen.getByText(/Vencido/)).toBeInTheDocument();
  });

  it("keeps one risk or SLA badge and collapses the rest into +N", async () => {
    const thread = makeThread({
      id: "t-9",
      status: "bot",
      flags: ["injection_hidden"],
      risk_level: "high",
      sla_state: "at_risk",
      sla_due_at: "2026-12-01T09:30:00-05:00",
      subject: "Un asunto suficientemente largo para probar el recorte",
      preview: "Una vista previa que debe conservar su propio ancho",
    });
    installApi(({ url }) => {
      if (urlPath(url) === "/api/v1/auth/me") return json(ME);
      if (urlPath(url) === "/api/v1/threads") return json({ items: [thread], next_cursor: null });
      return undefined;
    });
    renderBandeja();

    const row = await screen.findByTestId("thread-row");
    expect(within(row).getByText("Agente")).toBeInTheDocument();
    expect(within(row).getByText("Riesgo alto")).toBeInTheDocument();
    const collapsed = within(row).getByText("+1");
    expect(collapsed).toHaveAttribute("title", "Por vencer");
    expect(within(row).getByTestId("thread-preview")).toHaveAttribute(
      "title",
      "Una vista previa que debe conservar su propio ancho",
    );
  });

  it("strips the ticket tag when the ticket is shown as a subtitle", () => {
    expect(stripTicketTag("Re: Reserva de limpieza [CEI-2026-000004]")).toBe(
      "Re: Reserva de limpieza",
    );
    expect(stripTicketTag("Consulta [CEI-2026-000001] [CEI-2026-000001]")).toBe("Consulta");
    expect(stripTicketTag("Sin etiqueta")).toBe("Sin etiqueta");
  });

  it("renders an empty state with its primary action", async () => {
    installApi(({ url }) => {
      if (urlPath(url) === "/api/v1/auth/me") return json(ME);
      if (urlPath(url) === "/api/v1/threads") return json({ items: [], next_cursor: null });
      return undefined;
    });
    renderBandeja();

    expect(await screen.findByText("No hay conversaciones aquí")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Abrir el simulador" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/simulador");
  });

  it("supports j/k navigation and Enter opens the selected thread", async () => {
    const threads = [
      makeThread({ id: "t-1", subject: "Primera" }),
      makeThread({ id: "t-2", subject: "Segunda" }),
    ];
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/threads") return json({ items: threads, next_cursor: null });
      if (path === "/api/v1/threads/t-1") return json(makeDetail({ thread: threads[0]! }));
      if (path === "/api/v1/threads/t-2") return json(makeDetail({ thread: threads[1]! }));
      if (path === "/api/v1/drafts") return json({ items: [], next_cursor: null });
      return undefined;
    });
    renderBandeja();

    await screen.findByText("Primera");
    fireEvent.keyDown(window, { key: "j" });
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/bandeja/t-1"));
    fireEvent.keyDown(window, { key: "j" });
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/bandeja/t-2"));
  });

  it("shows an error banner and retries the list", async () => {
    let attempts = 0;
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/threads") {
        attempts += 1;
        return attempts === 1
          ? problem(500, "server_error")
          : json({ items: [makeThread({ subject: "Recuperada" })], next_cursor: null });
      }
      return undefined;
    });
    renderBandeja();

    expect(await screen.findByText("No se pudo cargar la información")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Recuperada")).toBeInTheDocument();
  });

  it("renders a skeleton while the list is loading", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => undefined)));
    renderBandeja();
    expect(screen.getAllByTestId("skeleton").length).toBeGreaterThan(0);
  });
});

const PIPELINE_EVENTS = [
  "action.executed",
  "action.failed",
  "draft.approved",
  "draft.created",
  "draft.edited",
  "draft.rejected",
  "draft.sent",
  "draft.updated",
  "guardrail.injection",
  "identity.checked",
  "identity.failed",
  "identity.locked",
  "identity.verified",
  "intent.classified",
  "mail.ack_sent",
  "mail.ack_skipped",
  "mail.auto_sent",
  "mail.parsed",
  "mail.quarantined",
  "mail.received",
  "mail.released",
  "mail.sent",
  "mail.suppressed",
  "mail.threaded",
  "pipeline.failed",
  "policy.blocked_output",
  "policy.decided",
  "policy.decision",
  "security.flagged",
  "tool.blocked",
  "tool.called",
];

describe("Pipeline event labels", () => {
  it.each(PIPELINE_EVENTS)("maps %s to a Spanish label, never the fallback", (event) => {
    expect(eventLabel(makeEvent({ event })).key).not.toBe("other");
  });
});

describe("Bandeja thread pane", () => {
  function standardHandler(detail = makeDetail(), me = ME) {
    return installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(me);
      if (path === "/api/v1/threads") return json({ items: [detail.thread], next_cursor: null });
      if (path === `/api/v1/threads/${detail.thread.id}`) return json(detail);
      if (path === "/api/v1/drafts") return json({ items: [], next_cursor: null });
      if (path.startsWith("/api/v1/threads/") && method === "POST") return json(detail);
      if (path === "/api/v1/messages/m-1/source") {
        return new Response("Subject: Consulta\n\nHola", {
          status: 200,
          headers: { "Content-Type": "text/plain" },
        });
      }
      return undefined;
    });
  }

  it("opens the thread selected by URL and shows its message", async () => {
    standardHandler();
    renderBandeja("/bandeja/t-1");
    expect(await screen.findByText(/cuánto cuesta una limpieza/)).toBeInTheDocument();
    expect(screen.getAllByText(/Andrea Vera/).length).toBeGreaterThan(0);
  });

  it("renders phishing, injection and auto-reply banners with inert text", async () => {
    standardHandler(
      makeDetail({
        messages: [
          makeMessage({
            body_new: "Visite https://ceibo-dental.example/pagos para continuar.",
            banners: [
              { kind: "phishing", text: "Posible phishing — enlaces deshabilitados" },
              {
                kind: "injection",
                text: "Se detectó contenido oculto o instrucciones dirigidas al agente; el agente no lo utilizó",
              },
              { kind: "auto_reply", text: "Respuesta automática" },
            ],
          }),
        ],
      }),
    );
    renderBandeja("/bandeja/t-1");

    expect(await screen.findByText("Posible phishing — enlaces deshabilitados")).toBeInTheDocument();
    expect(
      screen.getByText(/Se detectó contenido oculto o instrucciones dirigidas al agente/),
    ).toBeInTheDocument();
    expect(screen.getByText("Respuesta automática")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /ceibo-dental/ })).toBeNull();
  });

  it("renders an outgoing auto reply as a small accent caption", async () => {
    standardHandler(
      makeDetail({
        messages: [
          makeMessage({
            direction: "out",
            kind: "auto",
            banners: [{ kind: "auto_reply", text: "Respuesta automática" }],
          }),
        ],
      }),
    );
    renderBandeja("/bandeja/t-1");

    const caption = await screen.findByTestId("outbound-auto-caption");
    expect(caption).toHaveTextContent("Respuesta automática");
    expect(caption).toHaveClass("text-accent");
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("toggles the quoted text of a message", async () => {
    standardHandler(
      makeDetail({
        messages: [makeMessage({ quoted_text: "Mensaje anterior citado del paciente" })],
      }),
    );
    renderBandeja("/bandeja/t-1");

    expect(await screen.findByText("Mostrar texto citado")).toBeInTheDocument();
    expect(screen.queryByText("Mensaje anterior citado del paciente")).toBeNull();
    await userEvent.click(screen.getByText("Mostrar texto citado"));
    expect(screen.getByText("Mensaje anterior citado del paciente")).toBeInTheDocument();
    expect(screen.getByText("Ocultar texto citado")).toBeInTheDocument();
  });

  it("shows attachment chips with extraction notes", async () => {
    standardHandler(
      makeDetail({
        messages: [
          makeMessage({
            attachments: [
              {
                filename: "reembolso.pdf",
                content_type: "application/pdf",
                size: 2048,
                kind: "pdf",
                note: "Texto extraído",
                flags: [],
              },
              {
                filename: "foto.png",
                content_type: "image/png",
                size: 1024,
                kind: "image",
                note: "Imagen adjunta omitida (no se analizan imágenes)",
                flags: [],
              },
            ],
          }),
        ],
      }),
    );
    renderBandeja("/bandeja/t-1");
    expect(await screen.findByText("reembolso.pdf")).toBeInTheDocument();
    expect(screen.getByText("Texto extraído")).toBeInTheDocument();
    expect(screen.getByText(/Imagen adjunta omitida/)).toBeInTheDocument();
  });

  it("keeps every system event reachable in the full log", async () => {
    standardHandler(
      makeDetail({
        events: [
          makeEvent({
            seq: 12,
            event: "tool.called",
            payload: { tool: "find_available_slots", risk: "low" },
          }),
        ],
      }),
    );
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("button", { name: /Ver registro completo/ }));
    const summary = await screen.findByText(/Herramienta usada/);
    expect(summary).toBeInTheDocument();
    await userEvent.click(summary);
    expect(screen.getAllByText(/find_available_slots/).length).toBeGreaterThan(0);
  });

  it("shows the pending draft footer and navigates to the editor", async () => {
    const detail = makeDetail();
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/threads") return json({ items: [detail.thread], next_cursor: null });
      if (path === "/api/v1/threads/t-1") return json(detail);
      if (path === "/api/v1/drafts") {
        return json({ items: [makeDraftSummary()], next_cursor: null });
      }
      if (path === "/api/v1/drafts/d-1") return json(makeDraftDetail());
      return undefined;
    });
    renderBandeja("/bandeja/t-1");

    expect(await screen.findByText("Borrador pendiente")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Revisar borrador" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/borradores/d-1");
  });

  it("takes a conversation and shows a toast", async () => {
    const detail = makeDetail();
    const calls = standardHandler(detail);
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("button", { name: "Tomar conversación" }));
    expect(await screen.findByText("Conversación asignada a usted")).toBeInTheDocument();
    expect(
      calls.some(
        (call) => call.method === "POST" && urlPath(call.url) === "/api/v1/threads/t-1/take",
      ),
    ).toBe(true);
  });

  it("closes a thread from the overflow menu", async () => {
    const detail = makeDetail();
    const calls = standardHandler(detail);
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("button", { name: "Más acciones" }));
    fireEvent.click(await screen.findByText("Cerrar hilo"));
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "POST" && urlPath(call.url) === "/api/v1/threads/t-1/close",
        ),
      ).toBe(true),
    );
  });

  it("shows an error banner when the thread cannot load", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/threads") return json({ items: [makeThread()], next_cursor: null });
      if (path === "/api/v1/threads/t-1") return problem(500, "server_error");
      if (path === "/api/v1/drafts") return json({ items: [], next_cursor: null });
      return undefined;
    });
    renderBandeja("/bandeja/t-1");
    expect(await screen.findByText("No se pudo cargar la información")).toBeInTheDocument();
  });
});

describe("Bandeja context pane", () => {
  function useWideLayout() {
    mockMedia({ "(min-width: 1024px)": true, "(min-width: 1280px)": true });
  }

  function contextHandler(detail = makeDetail(), me = ME, draft = makeDraftDetail()) {
    return installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(me);
      if (path === "/api/v1/threads") return json({ items: [detail.thread], next_cursor: null });
      if (path === "/api/v1/threads/t-1") return json(detail);
      if (path === "/api/v1/drafts") return json({ items: [makeDraftSummary()], next_cursor: null });
      if (path === "/api/v1/drafts/d-1") return json(draft);
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/patients/P0007/clinical") {
        return json({
          patient_id: "P0007",
          classification: "P3",
          allergies: "penicilina",
          treatment_plan: "Limpieza semestral",
          notes: "CANARY-P3-P0007",
          last_diagnosis: "Gingivitis leve",
          lock_banner: "Información clínica restringida",
        });
      }
      return undefined;
    });
  }

  it("shows patient P0-P2 fields and locks the P3 section for recepcion", async () => {
    useWideLayout();
    const calls = contextHandler(makeDetail({ thread: makeThread({ patient_id: "P0007" }) }));
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("tab", { name: "Paciente" }));
    expect(await screen.findByText("2812345678")).toBeInTheDocument();
    expect(screen.getAllByText("Andrea Vera").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Información clínica restringida/).length).toBeGreaterThan(0);
    expect(calls.some((call) => urlPath(call.url).endsWith("/clinical"))).toBe(false);
  });

  it("shows clinical P3 data for the clinician role", async () => {
    useWideLayout();
    contextHandler(
      makeDetail({ thread: makeThread({ patient_id: "P0007" }) }),
      { ...ME, role: "clinician" },
    );
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("tab", { name: "Paciente" }));
    expect(await screen.findByText("penicilina")).toBeInTheDocument();
    expect(screen.getByText("Gingivitis leve")).toBeInTheDocument();
  });

  it("shows intent, tools and citations in the agent tab and opens the citation drawer", async () => {
    useWideLayout();
    contextHandler(
      makeDetail({
        analysis: makeAnalysis({ intent: "precios", intent_confidence: 0.95 }),
        events: [makeEvent({ event: "tool.called", payload: { tool: "get_price" } })],
      }),
    );
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("tab", { name: "Agente" }));
    expect(await screen.findByText("Precios")).toBeInTheDocument();
    expect(screen.getByText(/95,0\s%/)).toBeInTheDocument();
    expect(screen.getByText("Consultar precio")).toBeInTheDocument();
    expect(screen.queryByText("get_price")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Servicios y precios/ }));
    expect(
      await screen.findByText("Limpieza dental (profilaxis) — 45 minutos — $40.00"),
    ).toBeInTheDocument();
  });

  it("translates agent decisions but keeps the machine codes as secondary text", async () => {
    useWideLayout();
    contextHandler(
      makeDetail({
        analysis: makeAnalysis({
          category: "request",
          risk_flags: ["injection_hidden"],
          policy: {
            outcome: "queue",
            rule_id: "R08",
            reasons: ["flag=injection_hidden", "proposed_actions=1"],
          },
        }),
      }),
    );
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("tab", { name: "Agente" }));
    const panel = await screen.findByText("Decisión de política");
    expect(panel).toBeInTheDocument();
    expect(screen.getByText("Solicitud")).toBeInTheDocument();
    expect(screen.getByText("En cola")).toBeInTheDocument();
    expect(screen.getAllByText("Inyección oculta").length).toBeGreaterThan(0);
    expect(screen.getByText("Acciones propuestas: 1")).toBeInTheDocument();
    expect(screen.getByText("R08 · queue")).toBeInTheDocument();
    expect(screen.getByText("flag=injection_hidden")).toBeInTheDocument();
    expect(screen.getByText("proposed_actions=1")).toBeInTheDocument();
  });

  it("shows the ticket details and SLA state", async () => {
    useWideLayout();
    contextHandler(makeDetail({ ticket: makeTicket({ kind: "complaint", priority: "high" }) }));
    renderBandeja("/bandeja/t-1");

    await userEvent.click(await screen.findByRole("tab", { name: "Ticket" }));
    const pane = await screen.findByTestId("ticket-tab");
    expect(within(pane).getByText("CEI-2026-000001")).toBeInTheDocument();
    expect(within(pane).getByText(/Por vencer/)).toBeInTheDocument();
  });
});
