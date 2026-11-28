import {
  expect,
  expectNoSeriousViolations,
  login,
  test,
} from "./fixtures";

test("Evaluación starts a fake-model run and shows the 60 scenarios", async ({ page }) => {
  test.setTimeout(300_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "admin");
  await page.goto("/evaluacion");

  await expect(page.getByText("Todavía no hay evaluaciones")).toBeVisible();
  const run = page.getByRole("button", { name: "Ejecutar evaluación" });
  await expect(run).toBeEnabled();
  await expectNoSeriousViolations(page);
  await run.click();

  await expect(page.getByText("SC-001").first()).toBeVisible({ timeout: 240_000 });
  await expect(page.getByText("SC-060").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Tasa de éxito").first()).toBeVisible();
  await expect(page.getByText("Todavía no hay evaluaciones")).toHaveCount(0);
  // The demo clock is pinned to the seed date, not to the host's wall clock.
  await expect(page.getByText(/Última ejecución · 1 dic 2026/)).toBeVisible();
  await expect(page.getByTestId("eval-history-note")).toContainText("1 ejecución registrada");
  await expect(page.getByText("Precio de limpieza dental").first()).toBeVisible();

  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("Evaluación explains the admin-only run to recepcion", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "recepcion");
  await page.goto("/evaluacion");
  const run = page.getByRole("button", { name: "Ejecutar evaluación" });
  await expect(run).toBeDisabled();
  const trigger = page.getByTitle("Solo el administrador puede ejecutar evaluaciones");
  await expect(trigger).toBeVisible();
  await trigger.hover();
  await expect(
    page.getByText("Solo el administrador puede ejecutar evaluaciones").first(),
  ).toBeVisible();
  await expectNoSeriousViolations(page);
});
