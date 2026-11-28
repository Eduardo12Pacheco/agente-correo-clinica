import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { TooltipProvider } from "@/components/Tooltip";
import {
  makeAnalysis,
  makeDetail,
  makeDraftSummary,
  makeEvent,
} from "@/features/bandeja/testFixtures";
import { PipelinePanel } from "@/features/simulador/PipelinePanel";
import { SimuladorPage } from "@/features/simulador/SimuladorPage";
import {
  EMPTY_MAILBOX,
  PATIENTS,
  SCENARIOS,
  makeSimMessage,
} from "@/features/simulador/testFixtures";
import { installApi, json, problem, queryOf, urlPath } from "@/test/api";

const ME = { username: "recepcion", role: "recepcion", csrf_token: "csrf-token" };

function renderSimulador() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/simulador"]}>
        <TooltipProvider>
          <ToastProvider>
            <SimuladorPage />
          </ToastProvider>
        </TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function standardHandler(overrides: { mailbox?: unknown; scenarios?: unknown } = {}) {
  return installApi(({ url, method }) => {
    const path = urlPath(url);
    if (path === "/api/v1/auth/me") return json(ME);
    if (path === "/api/v1/patients") return json(PATIENTS);
    if (path === "/api/v1/channels/simulator/mailbox") {
      if (overrides.mailbox) return json(overrides.mailbox);
      return json({
        address: queryOf(url).get("address") ?? "",
        folder: queryOf(url).get("folder") ?? "INBOX",
        items: [makeSimMessage()],
      });
    }
    if (path === "/api/v1/channels/simulator/scenarios") {
      return json(overrides.scenarios ?? { items: SCENARIOS });
    }
    if (path.startsWith("/api/v1/channels/simulator/scenarios/") && method === "POST") {
      return json({ message_id: `m-${path.split("/").at(-2)}`, run_id: `run-${path.split("/").at(-2)}` }, 202);
    }
    if (path === "/api/v1/channels/simulator/emails" && method === "POST") {
      return json({ message_id: "m-compose", run_id: "run-compose" }, 202);
    }
    if (path === "/api/v1/drafts") return json({ items: [], next_cursor: null });
    return undefined;
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Simulador", () => {
  it("lists the persona mailbox and opens a message in the reading pane", async () => {
    standardHandler();
    renderSimulador();

    expect((await screen.findAllByText(/Consulta de precio de limpieza/)).length).toBeGreaterThan(0);
    expect(await screen.findByText(/el precio de la limpieza es \$40.00/)).toBeInTheDocument();
    expect(screen.getAllByText(/Buzón de:/).length).toBeGreaterThan(0);
  });

  it("shows the clinic sender and kind label instead of a bare type chip", async () => {
    standardHandler();
    renderSimulador();

    expect(
      (await screen.findAllByText("Recepción — Clínica Dental Ceibo")).length,
    ).toBeGreaterThan(0);
    expect((await screen.findAllByText("Respuesta automática")).length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText("Tipo", { exact: true })).toBeNull();
  });

  it("switches persona and requests the new mailbox", async () => {
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/patients") return json(PATIENTS);
      if (path === "/api/v1/channels/simulator/mailbox") {
        const address = queryOf(url).get("address") ?? "";
        return json({
          address,
          folder: "INBOX",
          items: [
            makeSimMessage({
              subject: address.includes("bruno") ? "Mensaje de Bruno" : "Mensaje de Andrea",
            }),
          ],
        });
      }
      if (path === "/api/v1/channels/simulator/scenarios") return json({ items: SCENARIOS });
      if (path === "/api/v1/drafts") return json({ items: [], next_cursor: null });
      return undefined;
    });
    renderSimulador();

    expect((await screen.findAllByText("Mensaje de Andrea")).length).toBeGreaterThan(0);
    await userEvent.click(screen.getByLabelText("Buzón de:"));
    await userEvent.click(await screen.findByText("Bruno Mendoza · P0012"));
    await waitFor(() =>
      expect(
        calls.some((call) => decodeURIComponent(call.url).includes("bruno@paciente.example")),
      ).toBe(true),
    );
    expect((await screen.findAllByText("Mensaje de Bruno")).length).toBeGreaterThan(0);
  });

  it("shows the empty inbox state with the compose action", async () => {
    standardHandler({ mailbox: EMPTY_MAILBOX });
    renderSimulador();

    expect(await screen.findByText("No hay mensajes en esta carpeta")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Redactar como paciente" }).length).toBeGreaterThan(0);
  });

  it("shows an error banner and retries the mailbox", async () => {
    let attempts = 0;
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/patients") return json(PATIENTS);
      if (path === "/api/v1/channels/simulator/mailbox") {
        attempts += 1;
        return attempts === 1
          ? problem(500, "server_error")
          : json({ ...EMPTY_MAILBOX, items: [makeSimMessage()] });
      }
      if (path === "/api/v1/channels/simulator/scenarios") return json({ items: SCENARIOS });
      return undefined;
    });
    renderSimulador();

    expect(await screen.findByText("No se pudo cargar la información")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect((await screen.findAllByText(/Consulta de precio de limpieza/)).length).toBeGreaterThan(0);
  });

  it("composes an email with validation and shows the copy under Enviados", async () => {
    const calls = standardHandler();
    renderSimulador();

    expect((await screen.findAllByText(/Consulta de precio de limpieza/)).length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: "Redactar como paciente" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Enviar" }));
    expect(within(dialog).getByText("Escriba un asunto.")).toBeInTheDocument();
    expect(within(dialog).getByText("Escriba un mensaje.")).toBeInTheDocument();

    await userEvent.type(within(dialog).getByLabelText("Asunto"), "Consulta de horario");
    await userEvent.type(within(dialog).getByLabelText("Mensaje"), "¿Atienden el sábado?");
    await userEvent.click(within(dialog).getByRole("button", { name: "Enviar" }));

    await waitFor(() => {
      const send = calls.find(
        (call) =>
          call.method === "POST" && urlPath(call.url) === "/api/v1/channels/simulator/emails",
      );
      expect(send).toBeDefined();
      expect(send?.body).toMatchObject({
        subject: "Consulta de horario",
        attachment_sample: "none",
      });
    });
    expect(await screen.findByText("Correo enviado al simulador")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Enviados" }));
    expect((await screen.findAllByText("Consulta de horario")).length).toBeGreaterThan(0);
  });

  it("prefills the reply subject and threading headers", async () => {
    const calls = standardHandler();
    renderSimulador();

    await screen.findByText(/el precio de la limpieza es \$40.00/);
    await userEvent.click(screen.getByRole("button", { name: "Responder" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Asunto")).toHaveValue(
      "Re: Consulta de precio de limpieza",
    );
    await userEvent.type(within(dialog).getByLabelText("Mensaje"), "Gracias, confirmo.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Enviar" }));

    await waitFor(() => {
      const send = calls.find(
        (call) =>
          call.method === "POST" && urlPath(call.url) === "/api/v1/channels/simulator/emails",
      );
      expect(send?.body).toMatchObject({
        in_reply_to: "<reply-1@ceibo-dental.example>",
        references: ["<reply-1@ceibo-dental.example>"],
      });
    });
  });

  it("filters scenarios and sends one through the API", async () => {
    const calls = standardHandler();
    renderSimulador();

    expect((await screen.findAllByText(/Consulta de precio de limpieza/)).length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: "Escenarios" }));
    const drawer = await screen.findByRole("dialog");
    await userEvent.type(
      within(drawer).getByLabelText("Buscar escenario por código o asunto"),
      "A01",
    );
    expect(within(drawer).getByText("Precio de una limpieza dental")).toBeInTheDocument();
    expect(within(drawer).queryByText("Paciente P0007 pide agendar limpieza")).toBeNull();

    await userEvent.click(within(drawer).getByRole("button", { name: "Enviar" }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.method === "POST" &&
            urlPath(call.url) === "/api/v1/channels/simulator/scenarios/A01/send",
        ),
      ).toBe(true),
    );
    expect(await screen.findByText("Escenario enviado")).toBeInTheDocument();
  });

  it("plays every step of a multi-email scenario", async () => {
    const calls = standardHandler();
    renderSimulador();

    expect((await screen.findAllByText(/Consulta de precio de limpieza/)).length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: "Escenarios" }));
    const drawer = await screen.findByRole("dialog");
    const row = await within(drawer).findByTestId("scenario-E01");
    await userEvent.click(within(row).getByRole("button", { name: "Reproducir" }));

    await waitFor(() => {
      const sent = calls
        .filter(
          (call) =>
            call.method === "POST" &&
            urlPath(call.url).startsWith("/api/v1/channels/simulator/scenarios/"),
        )
        .map((call) => urlPath(call.url).split("/").at(-2));
      expect(sent).toEqual(["E01", "E02", "E03"]);
    });
  });

  it("renders the pipeline stepper states from SSE events", async () => {
    const client = new QueryClient();
    render(
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <ToastProvider>
            <PipelinePanel
              runId="run-1"
              messageId="m-1"
              onOpenInbox={() => undefined}
              onOpenDraft={() => undefined}
            />
          </ToastProvider>
        </TooltipProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByTestId("pipeline-node-ingest")).toHaveAttribute("data-status", "pending");
    act(() => {
      window.dispatchEvent(
        new CustomEvent("clinic:sse", {
          detail: {
            type: "pipeline.step",
            data: { run_id: "run-1", node: "ingest", status: "running" },
          },
        }),
      );
    });
    expect(screen.getByTestId("pipeline-node-ingest")).toHaveAttribute("data-status", "running");
    act(() => {
      window.dispatchEvent(
        new CustomEvent("clinic:sse", {
          detail: {
            type: "pipeline.step",
            data: { run_id: "run-1", node: "ingest", status: "ok" },
          },
        }),
      );
    });
    expect(screen.getByTestId("pipeline-node-ingest")).toHaveAttribute("data-status", "ok");

    act(() => {
      window.dispatchEvent(
        new CustomEvent("clinic:sse", {
          detail: {
            type: "pipeline.finished",
            data: { run_id: "run-1", outcome: "auto_send", message_id: "m-1" },
          },
        }),
      );
    });
    expect(screen.getByText("Enviado automáticamente")).toBeInTheDocument();
    expect(screen.getByTestId("pipeline-node-classify")).toHaveAttribute(
      "data-status",
      "omitted",
    );
  });

  it("mirrors the persisted seven-stage stepper for a selected thread", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/drafts") {
        return json({
          items: [makeDraftSummary({ thread_id: "t-1", message_id: "m-other" })],
          next_cursor: null,
        });
      }
      if (path === "/api/v1/threads/t-1") {
        return json(
          makeDetail({
            events: [
              makeEvent({ seq: 1, event: "mail.received", payload: {} }),
              makeEvent({ seq: 2, event: "mail.parsed", payload: { warnings: 0 } }),
              makeEvent({ seq: 3, event: "security.flagged", payload: { flags: [] } }),
              makeEvent({
                seq: 4,
                event: "intent.classified",
                payload: { intent: "precios", confidence: 0.95 },
              }),
              makeEvent({ seq: 5, event: "tool.called", payload: { tool: "get_price" } }),
              makeEvent({
                seq: 6,
                event: "policy.decided",
                payload: { rule_id: "R14", outcome: "queue", reasons: ["proposed_actions=1"] },
              }),
              makeEvent({ seq: 7, event: "draft.created", payload: {} }),
            ],
            analysis: makeAnalysis({
              policy: { outcome: "queue", rule_id: "R14", reasons: ["proposed_actions=1"] },
            }),
          }),
        );
      }
      return undefined;
    });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <TooltipProvider>
            <ToastProvider>
              <PipelinePanel
                runId={null}
                messageId="m-1"
                threadId="t-1"
                onOpenInbox={() => undefined}
                onOpenDraft={() => undefined}
              />
            </ToastProvider>
          </TooltipProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const stepper = await screen.findByTestId("pipeline-stepper");
    expect(within(stepper).getByText("Seguridad")).toBeInTheDocument();
    expect(within(stepper).getByText("Política")).toBeInTheDocument();
    expect(screen.queryByTestId("pipeline-node-ingest")).toBeNull();
    expect((await screen.findAllByText("En cola de borradores")).length).toBeGreaterThan(0);
    expect(
      await screen.findByRole("button", { name: "Abrir borrador" }),
    ).toBeInTheDocument();
  });

  it("refetches the draft when the pipeline finishes queueing it", async () => {
    let draftAvailable = false;
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/drafts") {
        return json(
          draftAvailable
            ? {
                items: [
                  {
                    id: "d-9",
                    thread_id: "t-9",
                    message_id: "m-9",
                    ticket: null,
                    subject: "Borrador",
                    to: [],
                    status: "pending",
                    flags: [],
                    flag_labels: [],
                    confidence: 0.5,
                    proposed_actions_count: 0,
                    created_at: "2026-12-01T09:00:00-05:00",
                    sla_due_at: null,
                    sla_state: null,
                    risk_level: "low",
                    stale: false,
                  },
                ],
                next_cursor: null,
              }
            : { items: [], next_cursor: null },
        );
      }
      return undefined;
    });
    const onOpenDraft = vi.fn();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <ToastProvider>
            <PipelinePanel
              runId="run-2"
              messageId="m-9"
              onOpenInbox={() => undefined}
              onOpenDraft={onOpenDraft}
            />
          </ToastProvider>
        </TooltipProvider>
      </QueryClientProvider>,
    );

    // ``decide_policy`` announces the queue outcome before ``queue_draft`` has
    // inserted the row, so the first lookup legitimately returns an empty page.
    act(() => {
      window.dispatchEvent(
        new CustomEvent("clinic:sse", {
          detail: {
            type: "policy.decided",
            data: { message_id: "m-9", outcome: "queue", rule_id: "R14", reasons: [] },
          },
        }),
      );
    });
    expect(await screen.findByText("En cola de borradores")).toBeInTheDocument();
    await waitFor(() =>
      expect(calls.filter((call) => urlPath(call.url) === "/api/v1/drafts")).toHaveLength(1),
    );
    expect(screen.queryByRole("button", { name: "Abrir borrador" })).toBeNull();

    // The node completes only after the pending draft is committed.
    draftAvailable = true;
    act(() => {
      window.dispatchEvent(
        new CustomEvent("clinic:sse", {
          detail: {
            type: "pipeline.step",
            data: { run_id: "run-2", node: "queue_draft", status: "ok" },
          },
        }),
      );
    });

    const button = await screen.findByRole("button", { name: "Abrir borrador" });
    fireEvent.click(button);
    await waitFor(() => expect(onOpenDraft).toHaveBeenCalledWith("d-9"));
  });

  it("opens a draft from the pipeline outcome when the email was queued", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/drafts") {
        return json({
          items: [
            {
              id: "d-9",
              thread_id: "t-9",
              message_id: "m-9",
              ticket: null,
              subject: "Borrador",
              to: [],
              status: "pending",
              flags: [],
              flag_labels: [],
              confidence: 0.5,
              proposed_actions_count: 0,
              created_at: "2026-12-01T09:00:00-05:00",
              sla_due_at: null,
              sla_state: null,
              risk_level: "low",
              stale: false,
            },
          ],
          next_cursor: null,
        });
      }
      return undefined;
    });
    const onOpenDraft = vi.fn();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <ToastProvider>
            <PipelinePanel
              runId="run-2"
              messageId="m-9"
              onOpenInbox={() => undefined}
              onOpenDraft={onOpenDraft}
            />
          </ToastProvider>
        </TooltipProvider>
      </QueryClientProvider>,
    );
    act(() => {
      window.dispatchEvent(
        new CustomEvent("clinic:sse", {
          detail: {
            type: "pipeline.finished",
            data: { run_id: "run-2", outcome: "queue", message_id: "m-9" },
          },
        }),
      );
    });
    expect(await screen.findByText("En cola de borradores")).toBeInTheDocument();
    const button = await screen.findByRole("button", { name: "Abrir borrador" });
    fireEvent.click(button);
    await waitFor(() => expect(onOpenDraft).toHaveBeenCalled());
  });
});
