import { expect, expectNoSeriousViolations, login, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
});

test("login reaches the inbox and the shell renders", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Ingresar a la consola" })).toBeVisible();
  await expect(
    page.getByText("Clínica ficticia con datos sintéticos — demostración de portafolio."),
  ).toBeVisible();
  await login(page);
  await expect(page.getByText("Bandeja", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Cambiar a tema oscuro" })).toBeVisible();
});

test("wrong password shows an error under the field", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Usuario").fill("recepcion");
  await page.getByLabel("Contraseña").fill("clave-incorrecta");
  await page.getByRole("button", { name: "Ingresar" }).click();
  await expect(page.getByText("Usuario o contraseña incorrectos.")).toBeVisible();
  await expect(page.getByLabel("Contraseña")).toHaveAttribute("aria-invalid", "true");
});

test("unauthenticated visit to borradores redirects to login", async ({ page }) => {
  await page.goto("/borradores");
  await expect(page).toHaveURL(/\/login$/);
});

test("theme toggle persists after reload", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Cambiar a tema oscuro" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("nav rail shows tooltips when collapsed", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await login(page);
  await page.getByRole("link", { name: "Bandeja" }).hover();
  await expect(page.getByRole("tooltip")).toContainText("Bandeja");
});

test("command palette opens with Ctrl+K and navigates", async ({ page }) => {
  await login(page);
  await expect(page.getByRole("button", { name: /Buscar o ir a/ })).toBeVisible();
  // Let the shell effects (global hotkeys) attach before pressing the shortcut.
  await page.waitForTimeout(200);
  await page.keyboard.press("Control+k");
  const palette = page.getByRole("dialog");
  await expect(palette).toBeVisible();
  await palette.getByRole("textbox").fill("ajustes");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/ajustes$/);
});

test("no horizontal scroll at 1280x800", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await login(page);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("axe finds no serious or critical violations on login and shell", async ({ page }) => {
  await page.goto("/login");
  await expectNoSeriousViolations(page);

  await login(page);
  await expectNoSeriousViolations(page);

  await page.getByRole("button", { name: "Cambiar a tema oscuro" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expectNoSeriousViolations(page);
});

test("canonical shell geometry of DESIGN §10", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);

  const topbar = page.getByTestId("app-topbar");
  const rail = page.getByTestId("app-nav-rail");
  const topbarBox = await topbar.boundingBox();
  const railBox = await rail.boundingBox();
  expect(topbarBox).not.toBeNull();
  expect(railBox).not.toBeNull();
  expect(topbarBox?.x).toBeCloseTo(0, 0);
  expect(topbarBox?.y).toBeCloseTo(0, 0);
  expect(topbarBox?.width).toBeCloseTo(1440, 0);
  expect(topbarBox?.height).toBeCloseTo(56, 0);
  expect(railBox?.x).toBeCloseTo(0, 0);
  expect(railBox?.y).toBeCloseTo(56, 0);
  expect(railBox?.width).toBeCloseTo(64, 0);

  const search = page.getByRole("button", { name: /Buscar o ir a/ });
  const searchBox = await search.boundingBox();
  expect(searchBox?.width).toBeCloseTo(420, 0);
  expect((searchBox?.x ?? 0) + (searchBox?.width ?? 0) / 2).toBeCloseTo(720, 0);

  const active = page.getByRole("link", { name: "Bandeja" });
  const activeBox = await active.boundingBox();
  const barBox = await active.getByTestId("nav-active-bar").boundingBox();
  const hitBox = await active.getByTestId("nav-hit-area").boundingBox();
  expect(activeBox?.x).toBeCloseTo(0, 0);
  expect(activeBox?.width).toBeCloseTo(63, 0);
  expect(barBox?.x).toBeCloseTo(0, 0);
  expect(barBox?.width).toBeCloseTo(3, 0);
  expect(barBox?.height).toBeCloseTo(20, 0);
  expect(hitBox?.x).toBeCloseTo(11.5, 0);
  expect(hitBox?.width).toBeCloseTo(40, 0);
  expect(hitBox?.height).toBeCloseTo(40, 0);
  const hitBackground = await active
    .getByTestId("nav-hit-area")
    .evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(hitBackground).not.toBe("rgba(0, 0, 0, 0)");

  const dotBox = await page.getByTestId("model-dot").boundingBox();
  expect(dotBox?.width).toBeCloseTo(8, 0);
  expect(dotBox?.height).toBeCloseTo(8, 0);
  expect(
    await page.getByTestId("model-dot").evaluate((node) => getComputedStyle(node).borderRadius),
  ).not.toBe("0px");

  const rightItems = [
    page.getByTestId("model-dot"),
    page.getByText("Demo", { exact: true }),
    page.getByRole("button", { name: "Cambiar a tema oscuro" }),
    page.getByRole("button", { name: "Menú de usuario" }),
  ];
  let previous = -1;
  for (const item of rightItems) {
    const box = await item.boundingBox();
    expect(box?.x ?? -1).toBeGreaterThan(previous);
    previous = box?.x ?? -1;
  }
});
