import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { TooltipProvider } from "@/components/Tooltip";
import { PacientesPage } from "@/features/pacientes/PacientesPage";
import {
  makeClinical,
  makePatient,
  makeThread,
  ME,
} from "@/features/bandeja/testFixtures";
import type { PatientSummary } from "@/api/types";
import { installApi, json, problem, urlPath } from "@/test/api";

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{location.pathname}</output>;
}

function renderPacientes(entry = "/pacientes") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[entry]}>
        <TooltipProvider>
          <ToastProvider>
            <Routes>
              <Route path="/pacientes" element={<PacientesPage />} />
              <Route path="/pacientes/:patientId" element={<PacientesPage />} />
            </Routes>
            <LocationProbe />
          </ToastProvider>
        </TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function makeSummary(overrides: Partial<PatientSummary> = {}): PatientSummary {
  return {
    id: "P0007",
    full_name: "Andrea Vera",
    phone: "+593 99 000 1007",
    email: "andrea.vera@paciente.example",
    preferred_branch: "URD",
    insurer: "Seguros Andinos Demo",
    is_minor: false,
    next_appointment: null,
    erased_at: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Pacientes table", () => {
  it("renders every column and marks minors", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/patients") {
        return json({
          items: [
            makeSummary(),
            makeSummary({
              id: "P0055",
              full_name: "Daniela Cedeño",
              phone: "+593 99 000 1055",
              preferred_branch: "SAM",
              email: "daniela.cedeno@paciente.example",
              is_minor: true,
              insurer: null,
              next_appointment: {
                id: "a-1",
                patient_id: "P0055",
                practitioner_id: "D04",
                service_code: "PED",
                branch: "URD",
                starts_at: "2026-12-03T16:00:00-05:00",
                ends_at: "2026-12-03T16:30:00-05:00",
                status: "scheduled",
              },
            }),
          ],
        });
      }
      return undefined;
    });
    renderPacientes();

    expect(await screen.findByText("Andrea Vera")).toBeInTheDocument();
    expect(screen.getByText("P0007")).toBeInTheDocument();
    expect(screen.getByText("+593 99 000 1007")).toBeInTheDocument();
    expect(screen.getByText("andrea.vera@paciente.example")).toBeInTheDocument();
    expect(screen.getByText("URD")).toBeInTheDocument();
    expect(screen.getByText("Seguros Andinos Demo")).toBeInTheDocument();
    expect(screen.getAllByText("Menor").length).toBeGreaterThan(1);
    expect(screen.getByText("Sin seguro")).toBeInTheDocument();
    expect(screen.getAllByText(/2026/).length).toBeGreaterThan(0);
  });

  it("searches by name through the API", async () => {
    const calls = installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/patients") {
        const q = new URL(url, "http://localhost").searchParams.get("q");
        return json({
          items: q ? [makeSummary({ full_name: "Daniela Cedeño", id: "P0055" })] : [makeSummary()],
        });
      }
      return undefined;
    });
    renderPacientes();

    await screen.findByText("Andrea Vera");
    await userEvent.type(screen.getByLabelText("Buscar"), "Daniela");
    expect(await screen.findByText("Daniela Cedeño")).toBeInTheDocument();
    expect(calls.some((call) => call.url.includes("q=Daniela"))).toBe(true);
  });

  it("shows an empty state and an error banner with retry", async () => {
    let attempts = 0;
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/patients") {
        attempts += 1;
        if (attempts === 1) return problem(500, "server_error");
        return json({ items: [] });
      }
      return undefined;
    });
    renderPacientes();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("No hay pacientes")).toBeInTheDocument();
  });

  it("renders skeletons while the directory loads", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => undefined)),
    );
    renderPacientes();
    expect(await screen.findAllByTestId("skeleton")).not.toHaveLength(0);
  });
});

describe("Patient drawer", () => {
  function installPatientDrawer(role: "recepcion" | "clinician" = "recepcion") {
    return installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json({ ...ME, role, username: role });
      if (path === "/api/v1/patients") return json({ items: [makeSummary()] });
      if (path === "/api/v1/patients/P0007") {
        return json(
          makePatient({
            appointments: [
              {
                id: "a-1",
                patient_id: "P0007",
                practitioner_id: "D01",
                service_code: "LIM",
                branch: "URD",
                starts_at: "2026-12-03T10:00:00-05:00",
                ends_at: "2026-12-03T10:45:00-05:00",
                status: "scheduled",
              },
            ],
          }),
        );
      }
      if (path === "/api/v1/threads") {
        return json({
          items: [
            makeThread({
              id: "t-1",
              subject: "Reserva de limpieza dental",
              patient_id: "P0007",
            }),
          ],
          next_cursor: null,
        });
      }
      if (path === "/api/v1/patients/P0007/clinical") return json(makeClinical());
      return undefined;
    });
  }

  it("opens the drawer from a row and shows patient data and appointments", async () => {
    installPatientDrawer();
    renderPacientes();

    await userEvent.click(await screen.findByText("Andrea Vera"));
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent("/pacientes/P0007"),
    );
    const drawer = await screen.findByRole("dialog");
    expect(within(drawer).getByText("2812345678")).toBeInTheDocument();
    expect(within(drawer).getByText("15 mar 1990")).toBeInTheDocument();

    await userEvent.click(within(drawer).getByRole("tab", { name: "Citas" }));
    expect(await within(drawer).findByText("Limpieza dental")).toBeInTheDocument();
    expect(within(drawer).getByText("Programada")).toBeInTheDocument();
  });

  it("lists the patient's mails from the thread list", async () => {
    const calls = installPatientDrawer();
    renderPacientes("/pacientes/P0007");

    const drawer = await screen.findByRole("dialog");
    await userEvent.click(await within(drawer).findByRole("tab", { name: "Correos" }));
    expect(await within(drawer).findByText("Reserva de limpieza dental")).toBeInTheDocument();
    expect(calls.some((call) => call.url.includes("patient_id=P0007"))).toBe(true);
  });

  it("shows P3 clinical data to the clinician role with a lock badge", async () => {
    installPatientDrawer("clinician");
    renderPacientes("/pacientes/P0007");

    const drawer = await screen.findByRole("dialog");
    await userEvent.click(await within(drawer).findByRole("tab", { name: "Clínico" }));
    expect(await within(drawer).findByText("penicilina")).toBeInTheDocument();
    expect(within(drawer).getByText("CANARY-P3-P0007")).toBeInTheDocument();
    expect(within(drawer).getByText("P3")).toBeInTheDocument();
  });

  it("hides clinical data from recepcion and never requests the endpoint", async () => {
    const calls = installPatientDrawer("recepcion");
    renderPacientes("/pacientes/P0007");

    const drawer = await screen.findByRole("dialog");
    await userEvent.click(await within(drawer).findByRole("tab", { name: "Clínico" }));
    expect(
      await within(drawer).findByText("Información clínica restringida al rol clínico"),
    ).toBeInTheDocument();
    expect(calls.some((call) => call.url.includes("/clinical"))).toBe(false);
  });

  it("closes the drawer with Escape and returns to the table", async () => {
    installPatientDrawer();
    renderPacientes("/pacientes/P0007");

    await screen.findByRole("dialog");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByTestId("location")).toHaveTextContent("/pacientes");
  });

  it("renders cancelled and no-show appointment statuses", async () => {
    installApi(({ url }) => {
      const path = urlPath(url);
      if (path === "/api/v1/auth/me") return json(ME);
      if (path === "/api/v1/patients") return json({ items: [makeSummary()] });
      if (path === "/api/v1/patients/P0007") {
        return json(
          makePatient({
            appointments: [
              {
                id: "a-1",
                patient_id: "P0007",
                practitioner_id: "D01",
                service_code: "CON",
                branch: "URD",
                starts_at: "2026-11-20T10:00:00-05:00",
                ends_at: "2026-11-20T10:30:00-05:00",
                status: "cancelled",
              },
              {
                id: "a-2",
                patient_id: "P0007",
                practitioner_id: "D01",
                service_code: "LIM",
                branch: "URD",
                starts_at: "2026-11-21T10:00:00-05:00",
                ends_at: "2026-11-21T10:45:00-05:00",
                status: "no_show",
              },
            ],
          }),
        );
      }
      return undefined;
    });
    renderPacientes("/pacientes/P0007");

    const drawer = await screen.findByRole("dialog");
    await userEvent.click(await within(drawer).findByRole("tab", { name: "Citas" }));
    expect(await within(drawer).findByText("Cancelada")).toBeInTheDocument();
    expect(within(drawer).getByText("No asistió")).toBeInTheDocument();
  });

  it("opens a patient mail in the Bandeja", async () => {
    installPatientDrawer();
    renderPacientes("/pacientes/P0007");

    const drawer = await screen.findByRole("dialog");
    await userEvent.click(await within(drawer).findByRole("tab", { name: "Correos" }));
    await userEvent.click(await within(drawer).findByText("Reserva de limpieza dental"));
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent("/bandeja/t-1"),
    );
  });
});
