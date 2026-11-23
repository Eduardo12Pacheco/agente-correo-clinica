import {
  expect,
  expectNoSeriousViolations,
  login,
  test,
} from "./fixtures";

test("Evaluación shows the empty state and the disabled run button with a tooltip", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "admin");
  await page.goto("/evaluacion");

  await expect(page.getByText("Todavía no hay evaluaciones")).toBeVisible();
  const run = page.getByRole("button", { name: "Ejecutar evaluación" });
  await expect(run).toBeDisabled();
  const trigger = page.getByTitle("Disponible tras ejecutar `clinic-mail eval`");
  await expect(trigger).toBeVisible();
  await trigger.hover();
  await expect(page.getByText("Disponible tras ejecutar `clinic-mail eval`").first()).toBeVisible();
  await expectNoSeriousViolations(page);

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
