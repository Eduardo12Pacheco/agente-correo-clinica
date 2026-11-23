import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MailAccount, RuntimeSettings } from "@/api/types";
import { ToastProvider } from "@/components/Toast";
import { TooltipProvider } from "@/components/Tooltip";
import { AjustesPage } from "@/features/ajustes/AjustesPage";
import { installApi, json, problem, urlPath } from "@/test/api";

const RECEPCION = { username: "recepcion", role: "recepcion", csrf_token: "csrf" };
const ADMIN = { username: "admin", role: "admin", csrf_token: "csrf" };

const SETTINGS: RuntimeSettings = {
  autosend_enabled: true,
  autosend_threshold: 0.85,
  ack_enabled: true,
  poll_interval_s: 60,
  sla_first_response_minutes: 120,
  sla_emergency_minutes: 15,
  autosend_per_sender_24h: 3,
  autosend_per_hour: 30,
};

const ACCOUNT: MailAccount = {
  id: "sim",
  name: "Buzón del simulador",
  kind: "simulator",
  imap_host: null,
  imap_port: null,
  imap_security: null,
  smtp_host: null,
  smtp_port: null,
  smtp_security: null,
  username: null,
  auth_mode: "password",
  verify_certs: true,
  folders: {},
  enabled: true,
  auto_send_enabled: true,
};

const ACCOUNT_IMAP: MailAccount = {
  ...ACCOUNT,
  id: "imap-local",
  name: "Cuenta IMAP",
  kind: "imap",
  imap_host: "127.0.0.1",
  imap_port: 23993,
  imap_security: "ssl",
  smtp_host: "127.0.0.1",
  smtp_port: 23465,
  smtp_security: "ssl",
  username: "citas@ceibo-dental.example",
};

const STATUS = {
  model: { ok: true, provider: "fake", model: "fake", detail: "deterministic" },
  mailbox: {
    account_id: "sim",
    connected: true,
    mode: "simulator",
    last_ok_at: null,
    last_error: null,
  },
  counters: { pending_drafts: 0, at_risk: 0, breached: 0 },
  demo: true,
  clock: "2026-12-01T09:00:00-05:00",
  version: "0.1.0",
};

const POLICY = {
  rules: [
    { id: "R01", outcome: "suppress", title: "Remitente del propio buzón" },
    { id: "R14", outcome: "queue", title: "Caso por defecto" },
  ],
  tools: [
    {
      name: "get_price",
      risk: "low",
      approval: "No requiere aprobación",
      deferred: false,
    },
  ],
  classification: { P0: "Público" },
  autosend: {},
};

interface Options {
  me?: typeof RECEPCION | typeof ADMIN;
  settingsFails?: boolean;
  accountsFail?: boolean;
}

function mockApi(options: Options = {}) {
  const calls: Array<{ url: string; method: string; body: unknown }> = [];
  installApi(({ url, method, body }) => {
    calls.push({ url, method, body });
    const path = urlPath(url);
    if (path === "/api/v1/auth/me") return json(options.me ?? ADMIN);
    if (path === "/api/v1/status") return json(STATUS);
    if (path === "/api/v1/policy") return json(POLICY);
    if (path === "/api/v1/settings") {
      if (options.settingsFails) return problem(500, "server_error");
      return json(SETTINGS);
    }
    if (path === "/api/v1/mail/accounts") {
      if (options.accountsFail) return problem(500, "server_error");
      return json({ items: [ACCOUNT, ACCOUNT_IMAP] });
    }
    if (path === "/api/v1/mail/accounts/sim/test") {
      return json({
        ok: true,
        mode: "simulator",
        detail: "built-in simulator",
        capabilities: { idle: false, move: false, uidplus: false },
        sender: true,
      });
    }
    if (path === "/api/v1/mail/accounts/sim" && method === "PUT") {
      return json({ ...ACCOUNT, ...(body as object) });
    }
    if (path === "/api/v1/mail/accounts/imap-local" && method === "PUT") {
      return json({ ...ACCOUNT_IMAP, ...(body as object) });
    }
    if (path === "/api/v1/mail/accounts/imap-local/secret") {
      return problem(409, "keyring_unavailable", "no keyring");
    }
    if (path.startsWith("/api/v1/privacy/erase/")) {
      return json({ ok: true });
    }
    return undefined;
  });
  return calls;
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
            <AjustesPage />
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

describe("Ajustes", () => {
  it("shows account administration as read-only for recepcion", async () => {
    const calls = mockApi({ me: RECEPCION });
    renderPage();
    expect(await screen.findByText("Solo el administrador puede modificar esta sección")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar ajustes" })).not.toBeInTheDocument();
    expect(calls.some((call) => urlPath(call.url) === "/api/v1/mail/accounts")).toBe(false);
  });

  it("lists accounts and opens the edit drawer for admins", async () => {
    mockApi();
    renderPage();
    expect(await screen.findByText("Buzón del simulador")).toBeInTheDocument();
    const simRow = screen.getByText("Buzón del simulador").closest("tr");
    await userEvent.click(
      within(simRow as HTMLElement).getByRole("button", { name: "Editar cuenta" }),
    );
    const drawer = await screen.findByRole("dialog");
    expect(within(drawer).getByText("Cuenta · Buzón del simulador")).toBeInTheDocument();
    expect(within(drawer).getByLabelText("Nombre")).toHaveValue("Buzón del simulador");
    expect(within(drawer).getByRole("button", { name: "Probar conexión" })).toBeInTheDocument();
  });

  it("tests an account connection and shows capabilities", async () => {
    mockApi();
    renderPage();
    const simRow = (await screen.findByText("Buzón del simulador")).closest("tr");
    await userEvent.click(
      within(simRow as HTMLElement).getByRole("button", { name: "Editar cuenta" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Probar conexión" }));
    expect(await screen.findByText("Conexión correcta · simulator")).toBeInTheDocument();
    expect(screen.getByText("IDLE")).toBeInTheDocument();
  });

  it("saves a new auto-send threshold and shows a toast", async () => {
    const calls = mockApi();
    renderPage();
    const input = await screen.findByLabelText("Umbral de confianza");
    await userEvent.clear(input);
    await userEvent.type(input, "0.9");
    await userEvent.click(screen.getByRole("button", { name: "Guardar ajustes" }));
    await waitFor(() => {
      const put = calls.find(
        (call) => call.method === "PUT" && urlPath(call.url) === "/api/v1/settings",
      );
      expect((put?.body as { autosend_threshold?: number }).autosend_threshold).toBe(0.9);
    });
    expect((await screen.findAllByText("Ajustes guardados")).length).toBeGreaterThan(0);
  });

  it("rejects an out-of-range threshold before calling the API", async () => {
    const calls = mockApi();
    renderPage();
    const input = await screen.findByLabelText("Umbral de confianza");
    await userEvent.clear(input);
    await userEvent.type(input, "0.2");
    await userEvent.click(screen.getByRole("button", { name: "Guardar ajustes" }));
    expect(await screen.findByText("El umbral debe estar entre 0.50 y 1.00.")).toBeInTheDocument();
    expect(
      calls.some(
        (call) => call.method === "PUT" && urlPath(call.url) === "/api/v1/settings",
      ),
    ).toBe(false);
  });

  it("never echoes the write-only account secret", async () => {
    mockApi();
    renderPage();
    await screen.findByText("Cuenta IMAP");
    const row = screen.getByText("Cuenta IMAP").closest("tr");
    expect(row).not.toBeNull();
    await userEvent.click(within(row as HTMLElement).getByRole("button", { name: "Editar cuenta" }));
    const secret = screen.getByLabelText("Contraseña");
    await userEvent.type(secret, "super-secret-value");
    expect(secret).toHaveValue("super-secret-value");
    const drawer = screen.getByRole("dialog");
    await userEvent.click(within(drawer).getByRole("button", { name: "Guardar cuenta" }));
    expect(await screen.findByText(/Llavero no disponible/)).toBeInTheDocument();
    expect(secret).toHaveValue("");
    expect(document.body.textContent).not.toContain("super-secret-value");
  });

  it("renders the policy rules and tool matrix", async () => {
    mockApi();
    renderPage();
    expect(await screen.findByText("R01")).toBeInTheDocument();
    expect(screen.getByText("R14")).toBeInTheDocument();
    expect(screen.getByText("get_price")).toBeInTheDocument();
    expect(screen.getByText("No requiere aprobación")).toBeInTheDocument();
  });

  it("requires the exact patient id before erasing data", async () => {
    const calls = mockApi();
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Suprimir datos" }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Suprimir definitivamente" });
    expect(confirm).toBeDisabled();
    await userEvent.type(within(dialog).getByLabelText("ID del paciente"), "P0007");
    await userEvent.type(
      within(dialog).getByLabelText("Escriba P0007 para confirmar"),
      "P0007",
    );
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);
    await waitFor(() => {
      expect(
        calls.some((call) => urlPath(call.url) === "/api/v1/privacy/erase/P0007"),
      ).toBe(true);
    });
  });

  it("shows version, licence and the synthetic-data footer", async () => {
    mockApi();
    renderPage();
    expect(await screen.findByText("0.1.0")).toBeInTheDocument();
    expect(screen.getByText("MIT")).toBeInTheDocument();
    expect(
      screen.getByText("Clínica ficticia con datos sintéticos — demostración de portafolio."),
    ).toBeInTheDocument();
  });

  it("shows error banners for settings and accounts with retry", async () => {
    mockApi({ settingsFails: true, accountsFail: true });
    renderPage();
    expect(await screen.findByText("No se pudieron cargar los ajustes.")).toBeInTheDocument();
    expect(await screen.findByText("No se pudieron cargar las cuentas.")).toBeInTheDocument();
  });
});
