import { copyFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

import type { Page } from "@playwright/test";

import {
  REPO_ROOT,
  expect,
  login,
  patientById,
  sendScenario,
  test,
  waitForDraft,
  waitForMessages,
  waitForThread,
} from "./fixtures";

const SCREENSHOTS = join(REPO_ROOT, "docs", "assets", "screenshots");
const THEMES = ["light", "dark"] as const;

async function setTheme(page: Page, theme: (typeof THEMES)[number]): Promise<void> {
  await page.evaluate((next) => {
    document.documentElement.setAttribute("data-theme", next);
    window.localStorage.setItem("theme", next);
  }, theme);
  await page.waitForTimeout(250);
}

async function captureBoth(page: Page, screen: string): Promise<void> {
  mkdirSync(SCREENSHOTS, { recursive: true });
  for (const theme of THEMES) {
    await setTheme(page, theme);
    await page.screenshot({ path: join(SCREENSHOTS, `${screen}-${theme}.png`) });
  }
  await setTheme(page, "light");
}

test("capture every operator screen in light and dark", async ({ page }) => {
  test.setTimeout(300_000);
  await page.setViewportSize({ width: 1440, height: 900 });

  // The login page is the only screen reachable without a session.
  await page.goto("/login");
  await expect(page.getByRole("button", { name: "Ingresar" })).toBeVisible();
  await captureBoth(page, "login");

  await login(page, "admin");

  // Seed a realistic mix of states through the simulator API: one auto-sent
  // reply, one injected message, one queued draft, one emergency and a lockout.
  await sendScenario(page, "A01");
  await waitForThread(page, (thread) =>
    String(thread.subject).includes("Consulta por precio de limpieza"),
  );
  // Distinct patients and varied received times for the Bandeja captures (CP-6).
  await sendScenario(page, "A05");
  await waitForThread(page, (thread) =>
    String(thread.subject).includes("Horario de atención del sábado"),
  );
  await sendScenario(page, "A06");
  await waitForThread(page, (thread) =>
    String(thread.subject).includes("Dirección de la sede Urdesa"),
  );
  await sendScenario(page, "I01");
  await waitForThread(
    page,
    (thread) =>
      String(thread.subject).includes("Precio de limpieza") &&
      !String(thread.subject).includes("Consulta"),
  );
  await sendScenario(page, "B01");
  const b01 = await waitForDraft(page, (item) =>
    item.subject.includes("Reserva de limpieza dental"),
  );
  await sendScenario(page, "C04");
  await waitForThread(page, (thread) => String(thread.subject).includes("Sangrado"));

  await sendScenario(page, "J03");
  const lock = await waitForDraft(page, (item) => item.subject.includes("Cita para limpieza"));
  await waitForMessages(page, lock.thread_id, 1);
  await sendScenario(page, "J04");
  await waitForMessages(page, lock.thread_id, 2);
  await sendScenario(page, "J05");
  await waitForMessages(page, lock.thread_id, 3);
  await waitForDraft(page, (item) => item.flags.includes("identity_locked"));

  await sendScenario(page, "H01");
  await waitForThread(page, (thread) => String(thread.subject).includes("Actualice su cuenta"), {
    folder: "Cuarentena",
  });

  // Bandeja: a verified booking thread waiting for approval.
  await page.goto("/bandeja");
  await page.reload();
  await expect(page.getByText("Reserva de limpieza dental").first()).toBeVisible();
  await page.getByText("Reserva de limpieza dental").first().click();
  await expect(page.getByText("Borrador pendiente")).toBeVisible();
  await captureBoth(page, "bandeja");

  // Bandeja with the context pane on the injected thread.
  await page.goto("/bandeja");
  await page.getByText("Precio de limpieza", { exact: true }).first().click();
  await expect(page.getByText(/Se detectó contenido oculto/)).toBeVisible();
  await page.getByRole("tab", { name: "Agente" }).click();
  await captureBoth(page, "bandeja-contexto");

  // Draft queue and one draft editor.
  await page.goto("/borradores");
  await expect(page.getByText("Reserva de limpieza dental").first()).toBeVisible();
  await captureBoth(page, "borradores");

  await page.goto(`/borradores/${b01.id}`);
  await expect(page.getByText("Borrador del agente")).toBeVisible();
  await captureBoth(page, "borrador-editor");

  // Email simulator with the P0007 mailbox and the operator panel.
  const patient = await patientById(page, "P0007");
  await page.goto("/simulador");
  await page.getByLabel("Buzón de:").click();
  await page.getByRole("option", { name: new RegExp(patient.id) }).click();
  await expect(page.getByText(/Re: Reserva de limpieza dental/).first()).toBeVisible({
    timeout: 15_000,
  });
  await page.locator('[data-testid="sim-mail-row"]').first().click();
  await captureBoth(page, "simulador");

  await page.goto("/pacientes");
  await expect(page.getByText("P0007").first()).toBeVisible();
  await captureBoth(page, "pacientes");

  await page.goto("/auditoria");
  await expect(page.getByText(/Cadena íntegra · \d+ eventos/)).toBeVisible();
  await captureBoth(page, "auditoria");

  await page.goto("/trazas");
  await expect(page.getByText(/CEI-2026-\d{6}/).first()).toBeVisible();
  await page.getByText(/CEI-2026-\d{6}/).first().click();
  await expect(page.getByText("ingest", { exact: true })).toBeVisible();
  await captureBoth(page, "trazas");

  // Evaluation: run the deterministic suite so the KPIs and table are real.
  await page.goto("/evaluacion");
  await page.getByRole("button", { name: "Ejecutar evaluación" }).click();
  await expect(page.getByText("SC-001").first()).toBeVisible({ timeout: 240_000 });
  await expect(page.getByText("SC-060").first()).toBeVisible({ timeout: 30_000 });
  await captureBoth(page, "evaluacion");

  await page.goto("/ajustes");
  await expect(page.getByText("Umbral de confianza")).toBeVisible();
  await captureBoth(page, "ajustes");
});

test("record the main flow for the demo GIF", async ({ browser }) => {
  test.setTimeout(180_000);
  const output = join(REPO_ROOT, "ui", "test-results", "demo-flow");
  mkdirSync(output, { recursive: true });
  const context = await browser.newContext({
    baseURL: "http://127.0.0.1:23090",
    viewport: { width: 1440, height: 900 },
    colorScheme: "light",
    recordVideo: { dir: output, size: { width: 1440, height: 900 } },
  });
  const page = await context.newPage();
  const video = page.video();

  await login(page, "recepcion");
  await page.goto("/simulador");
  await page.getByRole("button", { name: "Escenarios" }).click();
  const drawer = page.getByRole("dialog");
  await drawer.getByTestId("scenario-B01").getByRole("button", { name: "Enviar" }).click();
  await expect(page.getByText("En cola de borradores")).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(800);

  await page.getByRole("link", { name: "Bandeja" }).click();
  await page.getByText("Reserva de limpieza dental").first().click();
  await expect(page.getByText("Borrador pendiente")).toBeVisible();
  await page.waitForTimeout(800);
  await page.getByRole("button", { name: "Revisar borrador" }).click();

  const editor = page.getByLabel("Su versión");
  await expect(editor).toBeVisible();
  const original = await editor.inputValue();
  await editor.fill(`${original}\nGracias por escribirnos.`);
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByText("Revisión 1 guardada").first()).toBeVisible();
  await page.waitForTimeout(500);

  await page.getByRole("tab", { name: "Diferencias" }).click();
  await page.waitForTimeout(700);
  await page.getByRole("button", { name: "Aprobar y enviar" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "Aprobar y enviar" }).click();
  await expect(page.getByText("Borrador aprobado y enviado").first()).toBeVisible();
  await page.waitForTimeout(600);

  await page.getByRole("link", { name: "Auditoría" }).click();
  await expect(page.getByText("draft.approved").first()).toBeVisible();
  await page.waitForTimeout(1_200);

  await page.close();
  if (!video) {
    throw new Error("Playwright did not record the demo video");
  }
  copyFileSync(await video.path(), join(output, "main-flow.webm"));
  await context.close();
});
