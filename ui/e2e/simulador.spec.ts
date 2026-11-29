import { expect, expectNoSeriousViolations, login, test } from "./fixtures";

test("Simulador sends a scenario and shows the automatic reply", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await page.goto("/simulador");

  await expect(page.getByText("No hay mensajes en esta carpeta")).toBeVisible();
  await page.getByRole("button", { name: "Escenarios" }).click();
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  await drawer.getByTestId("scenario-A01").getByRole("button", { name: "Enviar" }).click();

  await expect(page.getByText("Enviado automáticamente").first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/Re: Consulta por precio de limpieza/).first()).toBeVisible();
  await expect(page.getByTestId("pipeline-stepper")).toBeVisible();
  await expect(page.getByText("Recibido", { exact: true })).toBeVisible();

  await expectNoSeriousViolations(page);
  await page.getByRole("button", { name: "Redactar como paciente" }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expectNoSeriousViolations(page);
  await page.getByRole("button", { name: "Cancelar" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expectNoSeriousViolations(page);

  await page.goto("/simulador");
  await page.getByLabel("Buzón de:").click();
  await page.getByRole("option", { name: /P0001/ }).click();
  await page.locator('[data-testid="sim-mail-row"]').first().click();
  await expect(page.getByTestId("pipeline-stepper")).toBeVisible();
  await expect(page.getByText("Recibido", { exact: true })).toBeVisible();
});

test("Simulador queues a draft, composes mail and keeps layout", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await page.goto("/simulador");

  await page.getByRole("button", { name: "Escenarios" }).click();
  const drawer = page.getByRole("dialog");
  await drawer.getByTestId("scenario-B01").getByRole("button", { name: "Enviar" }).click();
  await expect(page.getByText("En cola de borradores")).toBeVisible({ timeout: 15_000 });
  const openDraft = page.getByRole("button", { name: "Abrir borrador" });
  await expect(openDraft).toBeVisible();
  await openDraft.click();
  await expect(page).toHaveURL(/\/borradores\/[^/]+$/);

  await page.goto("/simulador");
  await page.getByRole("button", { name: "Redactar como paciente" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Asunto").fill("Consulta de horario");
  await dialog.getByLabel("Mensaje").fill("¿Atienden el sábado?");
  await dialog.getByRole("button", { name: "Enviar" }).click();
  await expect(page.getByText("Correo enviado al simulador").first()).toBeVisible();
  await page.getByRole("tab", { name: "Enviados" }).click();
  await expect(page.getByText("Consulta de horario").first()).toBeVisible();

  await page.getByLabel("Buzón de:").click();
  await page.getByRole("option", { name: /P0007/ }).click();
  await expect(page.getByLabel("Buzón de:")).toContainText("P0007");

  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await expectNoSeriousViolations(page);
});
