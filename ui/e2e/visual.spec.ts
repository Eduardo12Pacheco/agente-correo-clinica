import type { Page } from "@playwright/test";

import {
  expect,
  login,
  patientById,
  sendScenario,
  test,
  waitForDraft,
  waitForThread,
} from "./fixtures";

const THEMES = ["light", "dark"] as const;

async function setTheme(page: Page, theme: (typeof THEMES)[number]): Promise<void> {
  await page.evaluate((next) => {
    document.documentElement.setAttribute("data-theme", next);
    window.localStorage.setItem("theme", next);
  }, theme);
  await page.waitForTimeout(250);
}

async function expectScreen(page: Page, screen: string): Promise<void> {
  for (const theme of THEMES) {
    await setTheme(page, theme);
    await expect(page).toHaveScreenshot(`${screen}-${theme}.png`, {
      animations: "disabled",
      caret: "hide",
      timeout: 20_000,
    });
  }
  await setTheme(page, "light");
}

test("visual regression of the four key screens", async ({ page }) => {
  test.skip(process.platform !== "linux", "visual baselines are Linux-only");
  test.setTimeout(240_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "admin");

  await sendScenario(page, "A01");
  await waitForThread(page, (thread) =>
    String(thread.subject).includes("Consulta por precio de limpieza"),
  );
  await sendScenario(page, "B01");
  const draft = await waitForDraft(page, (item) =>
    item.subject.includes("Reserva de limpieza dental"),
  );
  await sendScenario(page, "I01");
  await waitForThread(
    page,
    (thread) =>
      String(thread.subject).includes("Precio de limpieza") &&
      !String(thread.subject).includes("Consulta"),
  );

  await page.goto("/bandeja");
  await page.reload();
  await page.getByText("Reserva de limpieza dental").first().click();
  await expect(page.getByText("Borrador pendiente")).toBeVisible();
  await expectScreen(page, "bandeja");

  await page.goto(`/borradores/${draft.id}`);
  await expect(page.getByText("Borrador del agente")).toBeVisible();
  await expectScreen(page, "borrador-editor");

  const patient = await patientById(page, "P0007");
  await page.goto("/simulador");
  await page.getByLabel("Buzón de:").click();
  await page.getByRole("option", { name: new RegExp(patient.id) }).click();
  await expect(page.getByText(/Re: Reserva de limpieza dental/).first()).toBeVisible({
    timeout: 15_000,
  });
  await page.locator('[data-testid="sim-mail-row"]').first().click();
  await expectScreen(page, "simulador");

  await page.goto("/evaluacion");
  await expect(page.getByText("Todavía no hay evaluaciones")).toBeVisible();
  await expectScreen(page, "evaluacion");
});
