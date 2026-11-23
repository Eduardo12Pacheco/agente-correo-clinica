import { expect, login, test } from "./fixtures";

const SCREENS: Array<[string, string]> = [
  ["/bandeja", "Bandeja"],
  ["/borradores", "Borradores"],
  ["/simulador", "Simulador de correo"],
  ["/pacientes", "Pacientes"],
  ["/auditoria", "Auditoría"],
  ["/trazas", "Trazas"],
  ["/evaluacion", "Evaluación"],
  ["/ajustes", "Ajustes"],
];

test("no screen shows the T17 pending placeholder", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "admin");
  for (const [path, title] of SCREENS) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: title, level: 2 }).first()).toBeVisible();
    await expect(page.getByText("Pantalla pendiente de implementar")).toHaveCount(0);
  }
});
