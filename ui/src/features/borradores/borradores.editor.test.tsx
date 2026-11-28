import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { TooltipProvider } from "@/components/Tooltip";
import { DraftEditorPage } from "@/features/borradores/DraftEditorPage";
import {
  makeDraftDetail,
  makePatient,
  ME,
} from "@/features/bandeja/testFixtures";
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
              <Route path="/borradores" element={<p>queue route</p>} />
              <Route path="/borradores/:draftId" element={<DraftEditorPage />} />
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

describe("Draft editor", () => {
  function installEditor(overrides: Parameters<typeof makeDraftDetail>[0] = {}) {
    const detail = makeDraftDetail(overrides);
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1") return json(detail);
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      return undefined;
    });
    return { calls, detail };
  }

  it("shows citations, proposed actions and exactly three header actions", async () => {
    installEditor({
      proposed_actions: [
        {
          kind: "book",
          args: {},
          human_text: "Reservar Limpieza dental el 3 dic 10:00",
          risk: "medium",
          idempotency_key: "d-1:0",
        },
      ],
    });
    renderRoutes("/borradores/d-1");

    expect(await screen.findByText("Borrador del agente")).toBeInTheDocument();
    expect(screen.getByText("Servicios y precios")).toBeInTheDocument();
    expect(screen.getByText("Reservar Limpieza dental el 3 dic 10:00")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Guardar cambios" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Rechazar…" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aprobar y enviar" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Volver a la cola" })).toBeInTheDocument();
    expect(screen.getByText("Este borrador requiere revisión")).toBeInTheDocument();
  });

  it("saves a revision and renders the word-level diff with stats", async () => {
    const api = installApi((call) => {
      const path = urlPath(call.url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && call.method === "GET") return json(makeDraftDetail());
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1" && call.method === "PUT") {
        return json({
          revision: 1,
          diff: {
            segments: [
              { op: "equal", text: "Estimado/a Andrea: el precio es $40.00 " },
              { op: "insert", text: "Gracias. " },
            ],
            stats: { added: 1, removed: 0 },
          },
          stats: { added: 1, removed: 0 },
          warnings: [],
        });
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    const editor = await screen.findByLabelText("Su versión");
    await userEvent.clear(editor);
    await userEvent.type(editor, "Estimado/a Andrea: el precio es $40.00 Gracias. ");
    await userEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));

    await waitFor(() =>
      expect(api.some((call) => call.method === "PUT")).toBe(true),
    );
    expect(await screen.findByText("Revisión 1 guardada")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Diferencias" }));
    expect(await screen.findByText(/Gracias\./)).toBeInTheDocument();
    expect(screen.getByText("+1 / −0 palabras")).toBeInTheDocument();
  });

  it("requires acknowledging flags in the approval dialog before sending", async () => {
    const { calls } = installEditor({
      flags: ["identity_unverified"],
      flag_labels: ["Identidad sin verificar"],
    });
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    await userEvent.click(screen.getByRole("button", { name: "Aprobar y enviar" }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Aprobar y enviar" });
    expect(confirm).toBeDisabled();
    await userEvent.click(
      within(dialog).getByRole("checkbox", {
        name: "Revisé las advertencias y las acciones propuestas",
      }),
    );
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "POST" && call.url.includes("/drafts/d-1/approve"),
        ),
      ).toBe(true),
    );
  });

  it("approves directly when there are no flags or proposed actions", async () => {
    const calls = installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && method === "GET") {
        return json(makeDraftDetail({ flags: [], flag_labels: [], risk_level: "low" }));
      }
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1/approve") {
        return json(makeDraftDetail({ status: "sent" }));
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    await userEvent.click(screen.getByRole("button", { name: "Aprobar y enviar" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "POST" && call.url.includes("/drafts/d-1/approve"),
        ),
      ).toBe(true),
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps the draft pending and shows the filter violation on 422", async () => {
    installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && method === "GET") {
        return json(makeDraftDetail({ flags: [], flag_labels: [], risk_level: "low" }));
      }
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1/approve") {
        return problem(422, "output_blocked", "cedula_detected");
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    await userEvent.click(screen.getByRole("button", { name: "Aprobar y enviar" }));
    expect(
      await screen.findByText(/El filtro de salida bloqueó el borrador/),
    ).toBeInTheDocument();
    expect(screen.getByText("Pendiente")).toBeInTheDocument();
  });

  it("validates the rejection reason and posts reason and handoff", async () => {
    const calls = installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && method === "GET") return json(makeDraftDetail());
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1/reject") {
        return json(makeDraftDetail({ status: "rejected" }));
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    await userEvent.click(screen.getByRole("button", { name: "Rechazar…" }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Rechazar" });
    expect(confirm).toBeDisabled();
    await userEvent.type(within(dialog).getByLabelText("Motivo del rechazo"), "no");
    expect(confirm).toBeDisabled();
    await userEvent.clear(within(dialog).getByLabelText("Motivo del rechazo"));
    await userEvent.type(
      within(dialog).getByLabelText("Motivo del rechazo"),
      "Datos insuficientes",
    );
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "POST" && call.url.includes("/drafts/d-1/reject"),
        ),
      ).toBe(true),
    );
    const reject = calls.find((call) => call.url.includes("/drafts/d-1/reject"));
    expect(reject?.body).toEqual({ reason: "Datos insuficientes", handoff: true });
  });

  it("guards unsaved changes when leaving the editor", async () => {
    installEditor();
    renderRoutes("/borradores/d-1");

    const editor = await screen.findByLabelText("Su versión");
    await userEvent.type(editor, " Cambio sin guardar");
    await userEvent.click(screen.getByRole("button", { name: "Volver a la cola" }));
    expect(await screen.findByText("Cambios sin guardar")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Descartar cambios" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/borradores");
  });

  it("saves with Ctrl+S and approves with Ctrl+Enter", async () => {
    const calls = installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && method === "GET") {
        return json(makeDraftDetail({ flags: [], flag_labels: [], risk_level: "low" }));
      }
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1" && method === "PUT") {
        return json({
          revision: 1,
          diff: { segments: [], stats: { added: 0, removed: 0 } },
          stats: { added: 0, removed: 0 },
          warnings: ["url_not_allowed"],
        });
      }
      if (path === "/api/v1/drafts/d-1/approve") {
        return json(makeDraftDetail({ status: "sent" }));
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    const editor = await screen.findByLabelText("Su versión");
    await userEvent.type(editor, " Cambio");
    fireEvent.keyDown(window, { key: "s", ctrlKey: true });
    await waitFor(() => expect(calls.some((call) => call.method === "PUT")).toBe(true));
    expect(await screen.findByText(/advertencias del filtro de salida/)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Enter", ctrlKey: true });
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.method === "POST" && call.url.includes("/drafts/d-1/approve"),
        ),
      ).toBe(true),
    );
  });

  it("shows the original mail, agent analysis and linked patient in context tabs", async () => {
    installEditor();
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    expect(screen.getByText(/Buenos días, quisiera saber/)).toBeInTheDocument();
    const sender = screen.getByTitle("andrea@example.com");
    expect(sender).toHaveClass("truncate");
    await userEvent.click(screen.getByRole("tab", { name: "Agente" }));
    expect(await screen.findByText(/R14 · queue/)).toBeInTheDocument();
    const chips = await screen.findByTestId("decision-chips");
    expect(within(chips).getByText(/Política R14/)).toBeInTheDocument();
    expect(within(chips).getAllByRole("link")[0]).toHaveAttribute(
      "href",
      expect.stringContaining("/trazas?run=run-1#trace-span-"),
    );
    await userEvent.click(screen.getByRole("tab", { name: "Paciente" }));
    expect(await screen.findByText("Andrea Vera")).toBeInTheDocument();
  });

  it("shows a conflict banner when the draft is no longer pending", async () => {
    installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && method === "GET") {
        return json(makeDraftDetail({ flags: [], flag_labels: [], risk_level: "low" }));
      }
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1/approve") {
        return problem(409, "draft_conflict", "sent");
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    await userEvent.click(screen.getByRole("button", { name: "Aprobar y enviar" }));
    expect(await screen.findByText("El borrador ya no está pendiente.")).toBeInTheDocument();
  });

  it("saves the edited subject in the revision payload", async () => {
    const calls = installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && method === "GET") return json(makeDraftDetail());
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1" && method === "PUT") {
        return json({
          revision: 1,
          diff: { segments: [], stats: { added: 0, removed: 0 } },
          stats: { added: 0, removed: 0 },
          warnings: [],
        });
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    await userEvent.clear(screen.getByLabelText("Asunto"));
    await userEvent.type(screen.getByLabelText("Asunto"), "Nuevo asunto");
    await userEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(calls.some((call) => call.method === "PUT")).toBe(true));
    const save = calls.find((call) => call.method === "PUT");
    expect(save?.body).toMatchObject({ subject: "Nuevo asunto" });
  });

  it("posts handoff false when the operator disables the switch", async () => {
    const calls = installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/drafts/d-1" && method === "GET") return json(makeDraftDetail());
      if (path === "/api/v1/patients/P0007") return json(makePatient());
      if (path === "/api/v1/drafts/d-1/reject") {
        return json(makeDraftDetail({ status: "rejected" }));
      }
      return undefined;
    });
    renderRoutes("/borradores/d-1");

    await screen.findByText("Borrador del agente");
    await userEvent.click(screen.getByRole("button", { name: "Rechazar…" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(
      within(dialog).getByLabelText("Motivo del rechazo"),
      "No aplica para el paciente",
    );
    await userEvent.click(within(dialog).getByRole("switch"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Rechazar" }));
    await waitFor(() =>
      expect(calls.some((call) => call.url.includes("/reject"))).toBe(true),
    );
    const reject = calls.find((call) => call.url.includes("/reject"));
    expect(reject?.body).toEqual({ reason: "No aplica para el paciente", handoff: false });
  });
});
