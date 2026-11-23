import {
  expect,
  expectNoSeriousViolations,
  getJson,
  login,
  patientById,
  test,
} from "./fixtures";

function problem(status: number, code: string): {
  status: number;
  contentType: string;
  body: string;
} {
  return {
    status,
    contentType: "application/problem+json",
    body: JSON.stringify({
      type: "about:blank",
      title: code,
      status,
      detail: code,
      code,
    }),
  };
}

async function openPatient(page: import("@playwright/test").Page, name: string): Promise<void> {
  await page.goto("/pacientes");
  await page.getByRole("searchbox", { name: "Buscar" }).fill(name);
  await page.getByText(name).first().click();
  await expect(page).toHaveURL(/\/pacientes\/P\d{4}$/);
}

test("Pacientes shows P3 clinical data to the clinician role", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "clinician");
  const patient = await patientById(page, "P0007");
  const clinical = await getJson<{
    allergies: string;
    notes: string;
  }>(page, "/api/v1/patients/P0007/clinical");

  await openPatient(page, patient.full_name);
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  await drawer.getByRole("tab", { name: "Clínico" }).click();
  await expect(drawer.getByText(clinical.allergies)).toBeVisible();
  await expect(drawer.getByText(clinical.notes)).toBeVisible();
  await expect(drawer.getByText("P3", { exact: true })).toBeVisible();
  await expect(
    drawer.getByText("Información clínica restringida al rol clínico"),
  ).toHaveCount(0);
  await expectNoSeriousViolations(page);

  await drawer.getByRole("tab", { name: "Citas" }).click();
  await expect(drawer.getByText("Limpieza dental").first()).toBeVisible();
  await expectNoSeriousViolations(page);
  await drawer.getByRole("tab", { name: "Datos" }).click();
  await expectNoSeriousViolations(page);
});

test("Pacientes hides P3 from recepcion and never requests the clinical endpoint", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const clinicalRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/clinical")) {
      clinicalRequests.push(request.url());
    }
  });
  await login(page);
  const patient = await patientById(page, "P0007");
  await openPatient(page, patient.full_name);

  const drawer = page.getByRole("dialog");
  await drawer.getByRole("tab", { name: "Clínico" }).click();
  await expect(
    drawer.getByText("Información clínica restringida al rol clínico"),
  ).toBeVisible();
  expect(clinicalRequests).toEqual([]);
  await expectNoSeriousViolations(page);
});

test("Pacientes search filters by name and handles loading and error states", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  const p0007 = await patientById(page, "P0007");
  const p0001 = await patientById(page, "P0001");

  await page.route(/\/api\/v1\/patients\?/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.fulfill(problem(500, "server_error"));
  });
  await page.goto("/pacientes");
  await expect(page.getByTestId("skeleton").first()).toBeVisible();
  await expect(page.getByRole("alert")).toBeVisible();

  await page.unroute(/\/api\/v1\/patients\?/);
  await page.getByRole("button", { name: "Reintentar" }).click();
  await page.getByRole("searchbox", { name: "Buscar" }).fill(p0007.full_name);
  await expect(page.getByText(p0007.full_name)).toBeVisible();
  await expect(page.getByText(p0001.full_name)).toHaveCount(0);

  await page.getByRole("searchbox", { name: "Buscar" }).fill("zzzz-no-existe");
  await expect(page.getByText("No hay pacientes")).toBeVisible();
  await expectNoSeriousViolations(page);
});
