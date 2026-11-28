import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AuditEvent } from "@/api/types";
import { TooltipProvider } from "@/components/Tooltip";
import { ToastProvider } from "@/components/Toast";
import { AuditoriaPage } from "@/features/auditoria/AuditoriaPage";
import { ChainCard } from "@/features/auditoria/ChainCard";
import { installApi, json, problem, queryOf, urlPath } from "@/test/api";

const ME = { username: "recepcion", role: "recepcion", csrf_token: "csrf" };

function event(overrides: Partial<AuditEvent> = {}): AuditEvent {
  return {
    seq: 1,
    ts: "2026-12-01T09:00:00-05:00",
    actor: "system",
    event: "mail.received",
    subject_type: "message",
    subject_id: "m1",
    hash: "0123456789abcdef0123456789abcdef",
    prev_hash: "0".repeat(64),
    payload: { message_id: "m1" },
    ...overrides,
  };
}

function renderPage(entry = "/auditoria") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[entry]}>
        <TooltipProvider>
          <ToastProvider>
            <AuditoriaPage />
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

describe("Auditoría", () => {
  it("renders the intact chain card and the event table", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/audit") {
        return json({ items: [event()], chain: { intact: true, events: 12, first_bad_seq: null }, next_cursor: null });
      }
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("Cadena íntegra · 12 eventos")).toBeInTheDocument();
    expect(screen.getByText("mail.received")).toBeInTheDocument();
    expect(screen.getByText("01234567")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Copiar identificador" }).length).toBeGreaterThan(0);
  });

  it("translates actors, subjects and events and deep-links one audit event", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/audit") {
        return json({
          items: [
            event({
              seq: 9,
              actor: "agent:12345678-1234-1234-1234-123456789abc",
              event: "draft.approved",
              subject_type: "draft",
              subject_id: "abcdef12-1234-1234-1234-123456789abc",
            }),
          ],
          chain: { intact: true, events: 1, first_bad_seq: null },
          next_cursor: null,
        });
      }
      return undefined;
    });
    renderPage("/auditoria?seq=9&event=draft.approved");
    expect((await screen.findAllByText("Agente · clasificación")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("12345678").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Borrador aprobado").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Borrador").length).toBeGreaterThan(0);
    expect(screen.getAllByText("abcdef12").length).toBeGreaterThan(0);
    expect(await screen.findByRole("dialog", { name: "Evento #9" })).toBeInTheDocument();
  });

  it("renders the tampered chain variant with the first bad sequence", () => {
    render(
      <TooltipProvider>
        <ChainCard
          chain={{ intact: false, events: 8, first_bad_seq: 3 }}
          verifying={false}
          lastVerify={null}
        />
      </TooltipProvider>,
    );
    expect(screen.getByText("Cadena alterada en el evento #3")).toBeInTheDocument();
  });

  it("singularizes a one-event chain and keeps verification inline", () => {
    const { container } = render(
      <TooltipProvider>
        <ChainCard
          chain={{ intact: true, events: 1, first_bad_seq: null }}
          verifying={false}
          lastVerify={null}
          onVerify={() => undefined}
        />
      </TooltipProvider>,
    );
    expect(screen.getByText("Cadena íntegra · 1 evento")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verificar ahora" })).toBeInTheDocument();
    expect(container.querySelector("header")).toBeNull();
  });

  it("offers verification only to admins and calls the verify endpoint", async () => {
    let verified = 0;
    installApi(({ url, method }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") {
        return json({ username: "admin", role: "admin", csrf_token: "csrf" });
      }
      if (path === "/api/v1/audit") {
        return json({ items: [], chain: { intact: true, events: 0, first_bad_seq: null }, next_cursor: null });
      }
      if (path === "/api/v1/audit/verify" && method === "GET") {
        verified += 1;
        return json({ ok: true, events: 0, broken_at: null, detail: "" });
      }
      return undefined;
    });
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Verificar ahora" }));
    await waitFor(() => expect(verified).toBe(1));
  });

  it("hides the verify button from recepcion users", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/audit") {
        return json({ items: [], chain: { intact: true, events: 0, first_bad_seq: null }, next_cursor: null });
      }
      return undefined;
    });
    renderPage();
    await screen.findByText("Cadena íntegra · 0 eventos");
    expect(screen.queryByRole("button", { name: "Verificar ahora" })).not.toBeInTheDocument();
  });

  it("sends the filter values to the audit endpoint", async () => {
    const calls: string[] = [];
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/audit") {
        calls.push(url);
        return json({ items: [event()], chain: { intact: true, events: 1, first_bad_seq: null }, next_cursor: null });
      }
      return undefined;
    });
    renderPage();
    await screen.findByText("mail.received");
    await userEvent.type(screen.getByLabelText("Evento"), "draft.approved");
    await userEvent.type(screen.getByLabelText("Actor"), "recepcion");
    await userEvent.click(screen.getByRole("button", { name: "Filtrar" }));
    await waitFor(() => {
      const last = calls.at(-1) ?? "";
      expect(queryOf(last).get("event")).toBe("draft.approved");
      expect(queryOf(last).get("actor")).toBe("recepcion");
    });
  });

  it("opens the payload drawer for a row and renders redacted JSON", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/audit") {
        return json({
          items: [event({ payload: { cedula: "*******678", ticket: "CEI-2026-000001" } })],
          chain: { intact: true, events: 1, first_bad_seq: null },
          next_cursor: null,
        });
      }
      return undefined;
    });
    renderPage();
    await userEvent.click(await screen.findByText("mail.received"));
    const drawer = await screen.findByRole("dialog");
    expect(within(drawer).getByText(/Evento #1/)).toBeInTheDocument();
    expect(within(drawer).getByText(/\*\*\*\*\*\*\*678/)).toBeInTheDocument();
  });

  it("shows the empty state when there are no events", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/audit") {
        return json({ items: [], chain: { intact: true, events: 0, first_bad_seq: null }, next_cursor: null });
      }
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("Sin eventos de auditoría")).toBeInTheDocument();
  });

  it("shows an error banner and retries", async () => {
    let attempts = 0;
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/audit") {
        attempts += 1;
        return attempts === 1
          ? problem(500, "server_error")
          : json({ items: [], chain: { intact: true, events: 0, first_bad_seq: null }, next_cursor: null });
      }
      return undefined;
    });
    renderPage();
    expect(await screen.findByText("No se pudo cargar la auditoría.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Cadena íntegra · 0 eventos")).toBeInTheDocument();
    expect(attempts).toBe(2);
  });
});
