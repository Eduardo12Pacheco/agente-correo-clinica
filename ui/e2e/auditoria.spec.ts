import {
  expect,
  expectNoSeriousViolations,
  login,
  sendScenario,
  test,
} from "./fixtures";

test("Auditoría shows the intact chain, narrows filters, opens payloads and exports CSV", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await sendScenario(page, "A01");
  await page.goto("/auditoria");

  await expect(page.getByText(/Cadena íntegra · \d+ eventos?/)).toBeVisible();
  await expect(page.getByText("mail.received").first()).toBeVisible();
  await expectNoSeriousViolations(page);

  await page.getByLabel("Evento").fill("mail.received");
  await page.getByRole("button", { name: "Filtrar" }).click();
  await expect(page.getByText("mail.received").first()).toBeVisible();
  await expect(page.getByText("auth.login")).toHaveCount(0);

  await page.getByText("mail.received").first().click();
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  await expect(drawer.getByText(/Evento #\d+/)).toBeVisible();
  await expect(drawer.getByText("Contenido del evento")).toBeVisible();
  await expectNoSeriousViolations(page);
  await drawer.getByRole("button", { name: "Cerrar" }).click();
  await expect(drawer).toBeHidden();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exportar CSV" }).click();
  expect((await download).suggestedFilename()).toBe("audit.csv");

  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await expectNoSeriousViolations(page);
});

test("Auditoría lets an admin verify the chain on demand", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "admin");
  await page.goto("/auditoria");
  await expect(page.getByText(/Cadena íntegra · \d+ eventos?/)).toBeVisible();
  await page.getByRole("button", { name: "Verificar ahora" }).click();
  await expect(page.getByText(/Cadena íntegra · \d+ eventos?/)).toBeVisible();
  await expectNoSeriousViolations(page);
});

test("Auditoría shows loading and error states with a working retry", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await page.route(/\/api\/v1\/audit\?/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.fulfill({
      status: 500,
      contentType: "application/problem+json",
      body: JSON.stringify({
        type: "about:blank",
        title: "server_error",
        status: 500,
        detail: "server_error",
        code: "server_error",
      }),
    });
  });
  await page.goto("/auditoria");
  await expect(page.getByTestId("skeleton").first()).toBeVisible();
  await expect(page.getByText("No se pudo cargar la auditoría.")).toBeVisible();
  await page.unroute(/\/api\/v1\/audit\?/);
  await page.getByRole("button", { name: "Reintentar" }).click();
  await expect(page.getByText(/Cadena íntegra · \d+ eventos?/)).toBeVisible();
});
