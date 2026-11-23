import { spawnSync } from "node:child_process";

import {
  REPO_ROOT,
  expect,
  expectNoSeriousViolations,
  getJson,
  login,
  test,
} from "./fixtures";

test("Ajustes saves the auto-send threshold and reflects it in the API", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "admin");
  await page.goto("/ajustes");

  const threshold = page.getByLabel("Umbral de confianza");
  await expect(threshold).toHaveValue("0.85");
  await threshold.fill("0.9");
  await page.getByRole("button", { name: "Guardar ajustes" }).click();
  await expect(page.getByText("Ajustes guardados").first()).toBeVisible();

  const settings = await getJson<{ autosend_threshold: number }>(page, "/api/v1/settings");
  expect(settings.autosend_threshold).toBe(0.9);
  await expectNoSeriousViolations(page);

  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("Ajustes is read-only for recepcion", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "recepcion");
  await page.goto("/ajustes");

  await expect(
    page.getByText("Solo el administrador puede modificar esta sección").first(),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Guardar ajustes" })).toHaveCount(0);
  await expect(page.getByLabel("Umbral de confianza")).toBeDisabled();
  await expectNoSeriousViolations(page);
});

test("Ajustes never echoes the write-only account secret", async ({ page, freshServer }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const added = spawnSync(
    "uv",
    [
      "run",
      "clinic-mail",
      "mail",
      "accounts",
      "add",
      "--id",
      "imap-local",
      "--name",
      "Cuenta IMAP",
      "--kind",
      "imap",
      "--host",
      "127.0.0.1",
      "--imap-port",
      "23993",
      "--smtp-port",
      "23465",
      "--security",
      "ssl",
      "--user",
      "citas@ceibo-dental.example",
      "--no-verify-certs",
    ],
    {
      cwd: REPO_ROOT,
      env: { ...process.env, CLINIC_HOME: freshServer.home },
      encoding: "utf8",
      timeout: 60_000,
    },
  );
  expect(added.status, added.stderr).toBe(0);

  await login(page, "admin");
  await page.goto("/ajustes");
  await expect(page.getByText("Cuenta IMAP")).toBeVisible();
  const row = page.getByText("Cuenta IMAP").locator("xpath=ancestor::tr");
  await row.getByRole("button", { name: "Editar cuenta" }).click();

  const drawer = page.getByRole("dialog");
  const secret = drawer.getByLabel("Contraseña");
  await secret.fill("canary-secret-value");
  await drawer.getByRole("button", { name: "Guardar cuenta" }).click();
  await expect(drawer.getByText(/Llavero no disponible/)).toBeVisible();
  await expect(secret).toHaveValue("");
  await expect(page.locator("body")).not.toContainText("canary-secret-value");
  await expectNoSeriousViolations(page);

  await drawer.getByRole("button", { name: "Cerrar" }).click();
  await page.reload();
  await expect(page.getByText("Cuenta IMAP")).toBeVisible();
  const rowAgain = page.getByText("Cuenta IMAP").locator("xpath=ancestor::tr");
  await rowAgain.getByRole("button", { name: "Editar cuenta" }).click();
  await expect(page.getByRole("dialog").getByLabel("Contraseña")).toHaveValue("");
});
