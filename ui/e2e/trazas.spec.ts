import {
  expect,
  expectNoSeriousViolations,
  getJson,
  login,
  sendScenario,
  test,
} from "./fixtures";

test("Trazas lists a run and renders its node timeline with durations", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await sendScenario(page, "A01");

  await expect
    .poll(
      async () => {
        const body = await getJson<{ items: { status: string }[] }>(
          page,
          "/api/v1/traces?limit=20",
        );
        return body.items.some((item) => item.status === "ok");
      },
      { timeout: 15_000 },
    )
    .toBe(true);

  await page.goto("/trazas");
  await expect(page.getByText(/CEI-2026-\d{6}/).first()).toBeVisible();
  await expect(page.getByText("Enviado automáticamente").first()).toBeVisible();
  await page.getByText(/CEI-2026-\d{6}/).first().click();

  await expect(page.getByText("ingest", { exact: true })).toBeVisible();
  await expect(page.getByText("finalize", { exact: true })).toBeVisible();
  await expect(page.getByText(/\d+(\.\d)? (ms|s)/).first()).toBeVisible();
  const durations = await page
    .locator('[data-testid="trace-bar"]')
    .evaluateAll((bars) => bars.map((bar) => Number(bar.getAttribute("data-duration"))));
  expect(durations.length).toBeGreaterThan(0);
  expect(durations.every((duration) => duration > 0)).toBe(true);
  expect(new Set(durations).size).toBeGreaterThan(1);
  await expectNoSeriousViolations(page);

  await page.getByText("ingest", { exact: true }).click();
  await expect(page.locator("pre").first()).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("Trazas shows the empty and error states", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await page.goto("/trazas");
  await expect(page.getByText("Sin trazas todavía")).toBeVisible();
  await expectNoSeriousViolations(page);

  await page.route(/\/api\/v1\/traces(\?|$)/, async (route) => {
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
  await page.goto("/trazas");
  await expect(page.getByText("No se pudo cargar la traza.")).toBeVisible();
  await page.unroute(/\/api\/v1\/traces(\?|$)/);
  await page.getByRole("button", { name: "Reintentar" }).click();
  await expect(page.getByText("Sin trazas todavía")).toBeVisible();
});
