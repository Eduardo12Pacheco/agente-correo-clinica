import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Route, Routes } from "react-router-dom";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginPage } from "@/features/login/LoginPage";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockFetch(handler: (url: string, init?: RequestInit) => Response): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => handler(String(input), init)),
  );
}

function renderLogin() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/bandeja" element={<div>Bandeja destino</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute("data-theme");
});

describe("LoginPage", () => {
  it("renders the Spanish login form and demo hint", () => {
    mockFetch(() => jsonResponse({}, 401));
    renderLogin();
    expect(screen.getByRole("heading", { name: "Ingresar a la consola" })).toBeInTheDocument();
    expect(screen.getByLabelText("Usuario")).toBeInTheDocument();
    expect(screen.getByLabelText("Contraseña")).toBeInTheDocument();
    expect(screen.getByText(/seed --demo-users/)).toBeInTheDocument();
    expect(
      screen.getByText("Clínica ficticia con datos sintéticos — demostración de portafolio."),
    ).toBeInTheDocument();
  });

  it("requires both fields", async () => {
    mockFetch(() => jsonResponse({}, 401));
    renderLogin();
    await userEvent.click(screen.getByRole("button", { name: "Ingresar" }));
    expect(screen.getByText("Ingrese su usuario y contraseña.")).toBeInTheDocument();
  });

  it("shows the error under the password field on invalid credentials", async () => {
    mockFetch((url) => {
      if (url.endsWith("/auth/me")) {
        return jsonResponse({ detail: "unauthorized" }, 401);
      }
      return jsonResponse({ title: "Unauthorized", status: 401, detail: "bad" }, 401);
    });
    renderLogin();
    await userEvent.type(screen.getByLabelText("Usuario"), "recepcion");
    await userEvent.type(screen.getByLabelText("Contraseña"), "incorrecta");
    await userEvent.click(screen.getByRole("button", { name: "Ingresar" }));
    expect(await screen.findByText("Usuario o contraseña incorrectos.")).toBeInTheDocument();
    expect(screen.getByLabelText("Contraseña")).toHaveAttribute("aria-invalid", "true");
  });

  it("navigates to the inbox after a successful login", async () => {
    mockFetch((url) => {
      if (url.endsWith("/auth/login")) {
        return jsonResponse({ username: "recepcion", role: "recepcion", csrf_token: "csrf" });
      }
      return jsonResponse({ detail: "unauthorized" }, 401);
    });
    renderLogin();
    await userEvent.type(screen.getByLabelText("Usuario"), "recepcion");
    await userEvent.type(screen.getByLabelText("Contraseña"), "demo-password");
    await userEvent.click(screen.getByRole("button", { name: "Ingresar" }));
    await waitFor(() => expect(screen.getByText("Bandeja destino")).toBeInTheDocument());
  });
});
