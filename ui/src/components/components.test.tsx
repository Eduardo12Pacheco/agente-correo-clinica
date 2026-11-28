import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Avatar } from "@/components/Avatar";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { ClassBadge } from "@/components/ClassBadge";
import { CommandPalette } from "@/components/CommandPalette";
import { ConfidenceMeter } from "@/components/ConfidenceMeter";
import { Dialog } from "@/components/Dialog";
import { DiffView } from "@/components/DiffView";
import { Drawer } from "@/components/Drawer";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { IconButton } from "@/components/IconButton";
import { Input } from "@/components/Input";
import { KeyValue } from "@/components/KeyValue";
import { LogoMark } from "@/components/LogoMark";
import { ModelBanner } from "@/components/ModelBanner";
import { PaneHeader } from "@/components/PaneHeader";
import { RiskBadge } from "@/components/RiskBadge";
import { Select } from "@/components/Select";
import { Skeleton } from "@/components/Skeleton";
import { SlaChip, remainingParts } from "@/components/SlaChip";
import { StatusBadge } from "@/components/StatusBadge";
import { Switch } from "@/components/Switch";
import { Table } from "@/components/Table";
import { Tabs } from "@/components/Tabs";
import { Textarea } from "@/components/Textarea";
import { ThreeCol } from "@/components/ThreeCol";
import { TraceTimeline } from "@/components/TraceTimeline";
import { mockMedia, renderWithProviders } from "@/test/render";

describe("Button and IconButton", () => {
  it("renders a primary button and keeps the label while loading", () => {
    renderWithProviders(
      <Button loading size="md">
        Enviar
      </Button>,
    );
    const button = screen.getByRole("button", { name: /Enviar/ });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toBeDisabled();
    expect(screen.getByText("Enviar")).toHaveClass("invisible");
  });

  it("calls onClick when enabled", async () => {
    const onClick = vi.fn();
    renderWithProviders(<Button onClick={onClick}>Abrir</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Abrir" }));
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("icon-only buttons expose an accessible label and a tooltip", async () => {
    renderWithProviders(<IconButton icon={<span />} label="Cerrar panel" />);
    const button = screen.getByRole("button", { name: "Cerrar panel" });
    await userEvent.hover(button);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Cerrar panel");
  });
});

describe("Input, Textarea and Select", () => {
  it("associates the label and helper text with the input", () => {
    renderWithProviders(<Input label="Usuario" helper="Su cuenta local" />);
    const input = screen.getByLabelText("Usuario");
    expect(input).toHaveAccessibleDescription("Su cuenta local");
  });

  it("marks invalid inputs and links the error", () => {
    renderWithProviders(<Input label="Usuario" error="Campo obligatorio" />);
    const input = screen.getByLabelText("Usuario");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Campo obligatorio")).toBeInTheDocument();
  });

  it("renders a labelled textarea", () => {
    renderWithProviders(<Textarea label="Mensaje" rows={6} />);
    expect(screen.getByLabelText("Mensaje")).toHaveAttribute("rows", "6");
  });

  it("shows textarea errors", () => {
    renderWithProviders(<Textarea label="Mensaje" error="Texto inválido" />);
    expect(screen.getByLabelText("Mensaje")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Texto inválido")).toBeInTheDocument();
  });

  it("opens a Radix select with its options", async () => {
    const onValueChange = vi.fn();
    renderWithProviders(
      <Select
        label="Sede"
        placeholder="Elija una sede"
        onValueChange={onValueChange}
        items={[
          { value: "URD", label: "Urdesa" },
          { value: "SAM", label: "Samborondón" },
        ]}
      />,
    );
    await userEvent.click(screen.getByLabelText("Sede"));
    await userEvent.click(await screen.findByText("Samborondón"));
    expect(onValueChange).toHaveBeenCalledWith("SAM");
  });
});

describe("badges", () => {
  it("renders a soft badge", () => {
    renderWithProviders(<Badge variant="success">Listo</Badge>);
    expect(screen.getByText("Listo")).toHaveClass("bg-success-soft");
  });

  it.each([
    ["bot", "Agente"],
    ["human", "Humano"],
    ["pending_approval", "Aprobación"],
    ["locked", "Bloqueado"],
    ["closed", "Cerrado"],
  ])("renders the %s status badge with its Spanish label", (status, label) => {
    renderWithProviders(<StatusBadge status={status} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it.each([
    ["low", "Riesgo bajo"],
    ["medium", "Riesgo medio"],
    ["high", "Riesgo alto"],
  ])("renders the %s risk badge", (level, label) => {
    renderWithProviders(<RiskBadge level={level} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("locks P3 and P4 classification badges", () => {
    renderWithProviders(<ClassBadge level="P3" />);
    expect(screen.getByTitle("P3")).toBeInTheDocument();
  });

  it("renders P0 without a lock", () => {
    renderWithProviders(<ClassBadge level="P0" />);
    expect(screen.getByTitle("P0")).not.toHaveTextContent("🔒");
  });
});

describe("layout primitives", () => {
  it("renders a card header and action", () => {
    renderWithProviders(
      <Card title="Modelo" action={<button type="button">Editar</button>}>
        Contenido
      </Card>,
    );
    expect(screen.getByRole("heading", { name: "Modelo" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Editar" })).toBeInTheDocument();
  });

  it("renders skeleton placeholders", () => {
    renderWithProviders(<Skeleton lines={3} />);
    expect(screen.getByTestId("skeleton").children).toHaveLength(3);
  });

  it("renders an empty state with its primary action", async () => {
    const onAction = vi.fn();
    renderWithProviders(
      <EmptyState
        title="Sin borradores"
        text="No hay nada pendiente."
        actionLabel="Abrir simulador"
        onAction={onAction}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Abrir simulador" }));
    expect(onAction).toHaveBeenCalledOnce();
  });

  it("renders an error banner with retry", async () => {
    const onRetry = vi.fn();
    renderWithProviders(<ErrorBanner onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("links the offline model banner to settings", () => {
    renderWithProviders(<ModelBanner />);
    expect(screen.getByRole("link")).toHaveAttribute("href", "/ajustes");
  });

  it("renders avatar initials and the unknown marker", () => {
    const { rerender } = renderWithProviders(<Avatar name="Valeria Mendoza" />);
    expect(screen.getByText("VM")).toBeInTheDocument();
    rerender(<Avatar name={null} unknown />);
    expect(screen.getByText("?")).toBeInTheDocument();
  });

  it("renders the logo mark as decorative svg", () => {
    const { container } = renderWithProviders(<LogoMark />);
    const svg = container.querySelector("svg");
    expect(svg).toHaveAttribute("aria-hidden");
    expect(svg?.querySelector("path")?.getAttribute("d")).toBe(
      "M16 3c5 5 10 7 10 13 0 6-4.7 10-10 13C11.7 26 7 22 7 16 7 10 11 8 16 3Z",
    );
  });
});

describe("SlaChip, ConfidenceMeter and KeyValue", () => {
  it.each([
    ["on_time", "En plazo"],
    ["at_risk", "Por vencer"],
    ["breached", "Vencido"],
  ])("renders the %s SLA state with text", (state, label) => {
    renderWithProviders(<SlaChip state={state} />);
    expect(screen.getByText(new RegExp(label))).toBeInTheDocument();
  });

  it("shows the remaining SLA time", () => {
    renderWithProviders(
      <SlaChip
        state="on_time"
        dueAt="2026-12-01T11:00:00-05:00"
        now={new Date("2026-12-01T09:00:00-05:00")}
      />,
    );
    expect(screen.getByText(/2 h 0 min/)).toBeInTheDocument();
  });

  it("uses days above 24 hours and hides the number at 48 hours or more", () => {
    const now = new Date("2026-12-01T09:00:00-05:00");
    expect(remainingParts("2026-12-01T21:00:00-05:00", now)).toEqual({
      kind: "hours",
      hours: 12,
      minutes: 0,
    });
    expect(remainingParts("2026-12-02T15:00:00-05:00", now)).toEqual({
      kind: "days",
      days: 1,
      hours: 6,
    });
    expect(remainingParts("2026-12-03T09:00:00-05:00", now)).toEqual({ kind: "on_time" });
    expect(remainingParts("2026-11-30T09:00:00-05:00", now)).toEqual({ kind: "expired" });
  });

  it("shows minutes and seconds under one hour and escalates the colour", () => {
    const now = new Date("2026-12-01T09:00:00-05:00");
    const { rerender } = renderWithProviders(
      <SlaChip state="at_risk" dueAt="2026-12-01T09:45:00-05:00" now={now} />,
    );
    expect(screen.getByText("Por vencer · 45:00")).toHaveClass("bg-warning-soft");
    rerender(<SlaChip state="at_risk" dueAt="2026-12-01T09:09:30-05:00" now={now} />);
    expect(screen.getByText("Por vencer · 09:30")).toHaveClass("bg-danger-soft");
  });

  it("prints En plazo once when the SLA is far away", () => {
    renderWithProviders(
      <SlaChip
        state="on_time"
        dueAt="2026-12-03T09:00:00-05:00"
        now={new Date("2026-12-01T09:00:00-05:00")}
      />,
    );
    expect(screen.getAllByText(/En plazo/)).toHaveLength(1);
  });

  it("exposes confidence as an accessible meter", () => {
    renderWithProviders(<ConfidenceMeter value={0.92} label="Confianza" />);
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "92");
  });

  it("renders key/value rows", () => {
    renderWithProviders(
      <KeyValue items={[{ key: "ticket", label: "Solicitud", value: "CEI-2026-000001", mono: true }]} />,
    );
    expect(screen.getByText("Solicitud")).toBeInTheDocument();
    expect(screen.getByText("CEI-2026-000001")).toBeInTheDocument();
  });
});

interface Row {
  id: string;
  name: string;
  count: number;
}

describe("Table", () => {
  const columns = [
    { key: "name", header: "Nombre" },
    { key: "count", header: "Total", numeric: true },
  ];
  const rows: Row[] = [
    { id: "1", name: "Uno", count: 1 },
    { id: "2", name: "Dos", count: 2 },
  ];

  it("renders rows and opens one on click", async () => {
    const onRowClick = vi.fn();
    renderWithProviders(
      <Table columns={columns} rows={rows} rowKey={(row) => row.id} onRowClick={onRowClick} />,
    );
    await userEvent.click(screen.getByText("Dos"));
    expect(onRowClick).toHaveBeenCalledWith(rows[1]);
  });

  it("shows the empty state inside the table frame", () => {
    renderWithProviders(
      <Table<Row> columns={columns} rows={[]} rowKey={(row) => row.id} emptyTitle="Sin filas" />,
    );
    expect(screen.getByText("Sin filas")).toBeInTheDocument();
  });

  it("paginates beyond 50 rows", async () => {
    const many = Array.from({ length: 55 }, (_, index) => ({
      id: String(index),
      name: `Fila ${index}`,
      count: index,
    }));
    renderWithProviders(<Table columns={columns} rows={many} rowKey={(row) => row.id} />);
    expect(screen.queryByText("Fila 54")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Siguiente/ }));
    expect(screen.getByText("Fila 51")).toBeInTheDocument();
  });
});

describe("DiffView and TraceTimeline", () => {
  it("renders inserted and deleted words", () => {
    renderWithProviders(
      <DiffView
        segments={[
          { op: "equal", text: "Hola " },
          { op: "delete", text: "señor" },
          { op: "insert", text: "estimado" },
        ]}
        stats={{ added: 1, removed: 1 }}
      />,
    );
    expect(screen.getByText("estimado").tagName).toBe("INS");
    expect(screen.getByText("señor").tagName).toBe("DEL");
    expect(screen.getByText("+1 / −1")).toBeInTheDocument();
  });

  it("renders trace spans and expands their detail", async () => {
    renderWithProviders(
      <TraceTimeline
        spans={[
          { node: "ingest", duration_ms: 10, status: "ok", detail: { message: "ok" } },
          { node: "triage", duration_ms: 20, status: "error" },
        ]}
      />,
    );
    expect(screen.getByText("ingest")).toBeInTheDocument();
    await userEvent.click(screen.getByText("ingest"));
    expect(screen.getByText(/"message": "ok"/)).toBeInTheDocument();
  });
});

describe("Tabs, Switch, Dialog, Drawer", () => {
  it("switches tab content", async () => {
    renderWithProviders(
      <Tabs
        items={[
          { value: "uno", label: "Uno", content: <p>Contenido uno</p> },
          { value: "dos", label: "Dos", content: <p>Contenido dos</p> },
        ]}
      />,
    );
    expect(screen.getByText("Contenido uno")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Dos" }));
    expect(screen.getByText("Contenido dos")).toBeInTheDocument();
  });

  it("toggles the switch", async () => {
    const onCheckedChange = vi.fn();
    renderWithProviders(
      <Switch checked={false} onCheckedChange={onCheckedChange} label="Auto-envío" />,
    );
    await userEvent.click(screen.getByRole("switch"));
    expect(onCheckedChange).toHaveBeenCalledWith(true);
  });

  it("closes a dialog with Escape", async () => {
    const onOpenChange = vi.fn();
    renderWithProviders(
      <Dialog open onOpenChange={onOpenChange} title="Confirmar envío">
        <p>Contenido</p>
      </Dialog>,
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 0));
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });

  it("keeps keyboard focus inside an open dialog", async () => {
    renderWithProviders(
      <Dialog open onOpenChange={vi.fn()} title="Confirmar envío">
        <button type="button">Primero</button>
        <button type="button">Segundo</button>
      </Dialog>,
    );
    const dialog = screen.getByRole("dialog");
    await waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true));
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    expect(dialog.contains(document.activeElement)).toBe(true);
  });

  it("closes a drawer with Escape", async () => {
    const onOpenChange = vi.fn();
    renderWithProviders(
      <Drawer open onOpenChange={onOpenChange} title="Paciente">
        <p>Datos</p>
      </Drawer>,
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

describe("PaneHeader and ThreeCol", () => {
  const actions = [
    { key: "a", label: "Acción A", onClick: vi.fn() },
    { key: "b", label: "Acción B", onClick: vi.fn() },
    { key: "c", label: "Acción C", onClick: vi.fn() },
    { key: "d", label: "Acción D", onClick: vi.fn() },
  ];

  it("keeps at most three visible buttons and moves the rest into the overflow menu", async () => {
    renderWithProviders(<PaneHeader title="Bandeja" actions={actions} />);
    expect(screen.getByRole("button", { name: "Acción A" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Acción B" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Acción C" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Acción D" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Más acciones" }));
    expect(await screen.findByText("Acción D")).toBeInTheDocument();
  });

  it("can show fewer actions for a two-action pane such as a thread", async () => {
    renderWithProviders(<PaneHeader title="Hilo" actions={actions} maxVisible={2} />);
    expect(screen.getByRole("button", { name: "Acción A" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Acción B" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Acción C" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Más acciones" }));
    expect(await screen.findByText("Acción C")).toBeInTheDocument();
  });

  it("renders the three-pane grid at 1280px and above", () => {
    mockMedia({ "(min-width: 1280px)": true, "(min-width: 1024px)": true });
    renderWithProviders(
      <ThreeCol list={<p>Lista</p>} main={<p>Hilo</p>} context={<p>Contexto</p>} />,
    );
    expect(screen.getByTestId("threecol-wide")).toBeInTheDocument();
    expect(screen.getByText("Contexto")).toBeInTheDocument();
  });

  it("renders the context pane as a drawer between 1024 and 1279px", () => {
    mockMedia({ "(min-width: 1280px)": false, "(min-width: 1024px)": true });
    renderWithProviders(
      <ThreeCol
        list={<p>Lista</p>}
        main={<p>Hilo</p>}
        context={<p>Contexto</p>}
        contextOpen
      />,
    );
    expect(screen.getByTestId("threecol-medium")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Contexto" })).toBeInTheDocument();
  });

  it("renders a single pane below 1024px", () => {
    mockMedia({ "(min-width: 1280px)": false, "(min-width: 1024px)": false });
    renderWithProviders(
      <ThreeCol
        list={<p>Lista</p>}
        main={<p>Hilo</p>}
        context={<p>Contexto</p>}
        mobilePane="list"
      />,
    );
    expect(screen.getByTestId("threecol-mobile")).toHaveTextContent("Lista");
    expect(screen.queryByText("Hilo")).not.toBeInTheDocument();
  });
});

describe("CommandPalette", () => {
  it("filters items and selects with Enter", async () => {
    const onSelect = vi.fn();
    const onOpenChange = vi.fn();
    renderWithProviders(
      <CommandPalette
        open
        onOpenChange={onOpenChange}
        items={[
          { key: "bandeja", label: "Bandeja", onSelect },
          { key: "ajustes", label: "Ajustes", onSelect: vi.fn() },
        ]}
      />,
    );
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "band" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledOnce();
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("shows the empty message when nothing matches", () => {
    renderWithProviders(<CommandPalette open onOpenChange={vi.fn()} items={[]} />);
    expect(screen.getByText("Sin resultados")).toBeInTheDocument();
  });
});
