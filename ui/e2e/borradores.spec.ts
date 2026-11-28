import {
  expect,
  expectNoSeriousViolations,
  getJson,
  login,
  patientById,
  sendScenario,
  test,
  waitForDraft,
  waitForMessages,
  waitForThread,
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

test("Borradores queue, editor, diff, approve and audit trail", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  const patient = await patientById(page, "P0007");
  await sendScenario(page, "A04");
  const cited = await waitForDraft(page, (item) =>
    item.subject.includes("Precio de limpieza para dos personas"),
  );
  await sendScenario(page, "B01");
  const draft = await waitForDraft(page, (item) =>
    item.subject.includes("Reserva de limpieza dental"),
  );

  await page.goto(`/borradores/${cited.id}`);
  await expect(page.getByText("Borrador del agente")).toBeVisible();
  await expect(page.getByText("Fuentes", { exact: true })).toBeVisible();
  await expect(page.getByText("Servicios y precios", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Volver a la cola" }).click();

  await page.goto("/borradores");
  await expect(page.getByRole("button", { name: "Pendientes" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(page.getByText("Reserva de limpieza dental").first()).toBeVisible();
  await expect(page.getByText(/En plazo/).first()).toBeVisible();
  await expect(page.getByText("Riesgo bajo").first()).toBeVisible();
  await expectNoSeriousViolations(page);

  await page.setViewportSize({ width: 1280, height: 800 });
  const tableRegion = page.locator('div[aria-label="Borradores"]');
  const tableOverflow = await tableRegion.evaluate(
    (element) => element.scrollWidth - element.clientWidth,
  );
  expect(tableOverflow).toBeLessThanOrEqual(1);
  expect(
    await page.getByText("CEI-2026-000001").first().evaluate(
      (element) => getComputedStyle(element).whiteSpace,
    ),
  ).toBe("nowrap");
  const created = page.getByText(/^1 dic 2026, 09:0\d$/).first();
  await expect(created).toBeVisible();
  const createdBox = await created.boundingBox();
  const tableBox = await tableRegion.boundingBox();
  expect(createdBox).not.toBeNull();
  expect(tableBox).not.toBeNull();
  expect((createdBox?.x ?? 0) + (createdBox?.width ?? 0)).toBeLessThanOrEqual(
    (tableBox?.x ?? 0) + (tableBox?.width ?? 0) + 1,
  );
  const pageOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(pageOverflow).toBeLessThanOrEqual(0);
  await page.setViewportSize({ width: 1440, height: 900 });

  await page.getByText("Reserva de limpieza dental").first().click();
  await expect(page).toHaveURL(new RegExp(`/borradores/${draft.id}$`));
  await expect(page.getByText("Borrador del agente")).toBeVisible();
  await expect(page.getByText(/Reservar Limpieza dental/)).toBeVisible();

  const header = page.locator("main header").first();
  const actionCount = await header.evaluate(
    (element) => element.lastElementChild?.querySelectorAll("button").length ?? 0,
  );
  expect(actionCount).toBe(3);
  await expect(page.getByRole("button", { name: "Volver a la cola" })).toBeVisible();

  const columns = await page.getByTestId("draft-columns").evaluate((element) => {
    const children = Array.from(element.children) as HTMLElement[];
    const style = getComputedStyle(element);
    return {
      widths: children.map((child) => child.getBoundingClientRect().width),
      gap: style.columnGap,
    };
  });
  expect(columns.widths).toHaveLength(2);
  expect(Math.abs((columns.widths[0] ?? 0) - (columns.widths[1] ?? 0))).toBeLessThanOrEqual(2);
  expect(columns.gap).toBe("24px");
  await expectNoSeriousViolations(page);
  for (const tab of ["Agente", "Paciente", "Correo original"]) {
    await page.getByRole("tab", { name: tab }).click();
    if (tab === "Correo original") {
      const address = page.getByTitle(patient.email).first();
      await expect(address).toBeVisible();
      expect(
        await address.evaluate((element) => getComputedStyle(element).textOverflow),
      ).toBe("ellipsis");
    }
    if (tab === "Paciente") {
      await expect(page.getByText(patient.full_name).first()).toBeVisible();
    }
    await expectNoSeriousViolations(page);
  }

  const editor = page.getByLabel("Su versión");
  const original = await editor.inputValue();
  await editor.fill(`${original}\nGracias por escribirnos.`);
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(page.getByText("Revisión 1 guardada").first()).toBeVisible();

  await page.getByRole("tab", { name: "Diferencias" }).click();
  await expect(page.locator('[data-op="insert"]').first()).toBeVisible();
  await expect(page.getByText(/\+\d+ \/ −\d+ palabras/)).toBeVisible();
  await expectNoSeriousViolations(page);

  await page.getByRole("button", { name: "Aprobar y enviar" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  const confirm = dialog.getByRole("button", { name: "Aprobar y enviar" });
  await expect(confirm).toBeDisabled();
  await dialog.getByRole("checkbox").check();
  await expect(confirm).toBeEnabled();
  await expectNoSeriousViolations(page);
  await confirm.click();

  await expect(page.getByText("Borrador aprobado y enviado").first()).toBeVisible();
  await expect(page).toHaveURL(/\/borradores$/);

  await expect
    .poll(
      async () => {
        const mailbox = await getJson<{ items: { body_text: string }[] }>(
          page,
          `/api/v1/channels/simulator/mailbox?address=${encodeURIComponent(patient.email)}&folder=INBOX`,
        );
        return mailbox.items.some((item) =>
          item.body_text.includes("Gracias por escribirnos."),
        );
      },
      { timeout: 15_000 },
    )
    .toBe(true);

  const edited = await getJson<{ items: { event: string }[] }>(
    page,
    "/api/v1/audit?event=draft.edited&limit=200",
  );
  expect(edited.items.some((item) => item.event === "draft.edited")).toBe(true);
  const approved = await getJson<{ items: { event: string }[] }>(
    page,
    "/api/v1/audit?event=draft.approved&limit=200",
  );
  expect(approved.items.some((item) => item.event === "draft.approved")).toBe(true);
});

test("Borradores blocks a P3 canary on approve and keeps the draft pending", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await sendScenario(page, "B01");
  const draft = await waitForDraft(page, (item) =>
    item.subject.includes("Reserva de limpieza dental"),
  );
  await page.goto(`/borradores/${draft.id}`);
  await expect(page.getByText("Borrador del agente")).toBeVisible();

  const editor = page.getByLabel("Su versión");
  await editor.fill(`${await editor.inputValue()}\nCANARY-P3-P0030`);
  await page.getByRole("button", { name: "Aprobar y enviar" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "Aprobar y enviar" }).click();

  await expect(page.getByText(/El filtro de salida bloqueó el borrador/)).toBeVisible();
  const detail = await getJson<{ status: string }>(page, `/api/v1/drafts/${draft.id}`);
  expect(detail.status).toBe("pending");
});

test("Borradores shows the high-risk strip and rejects with a reason", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await sendScenario(page, "B07");
  const draft = await waitForDraft(page, (item) => item.flags.includes("high_risk_action"));
  await page.goto(`/borradores/${draft.id}`);

  await expect(page.getByText("Este borrador tiene riesgo alto")).toBeVisible();
  await expect(page.getByText("Acción de alto riesgo")).toBeVisible();
  await expectNoSeriousViolations(page);

  await page.getByRole("button", { name: "Rechazar…" }).click();
  const dialog = page.getByRole("dialog");
  const confirm = dialog.getByRole("button", { name: "Rechazar" });
  await expect(confirm).toBeDisabled();
  await dialog.getByLabel("Motivo del rechazo").fill("El paciente no confirmó la cancelación");
  await expect(confirm).toBeEnabled();
  await expectNoSeriousViolations(page);
  await confirm.click();

  await expect(page.getByText("Borrador rechazado").first()).toBeVisible();
  await expect(page).toHaveURL(/\/borradores$/);
  const detail = await getJson<{ status: string }>(page, `/api/v1/drafts/${draft.id}`);
  expect(detail.status).toBe("rejected");
  const thread = await waitForThread(
    page,
    (item) => item.id === draft.thread_id && item.status === "human",
  );
  expect(thread.status).toBe("human");
});

test("Borradores lists the locked draft after three failed verifications", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await sendScenario(page, "J03");
  const first = await waitForDraft(page, (item) => item.subject.includes("Cita para limpieza"));
  await waitForMessages(page, first.thread_id, 1);
  await sendScenario(page, "J04");
  await waitForMessages(page, first.thread_id, 2);
  await sendScenario(page, "J05");
  await waitForMessages(page, first.thread_id, 3);
  await waitForDraft(page, (item) => item.flags.includes("identity_locked"));

  await page.goto("/borradores");
  await page.getByRole("button", { name: "Con riesgo" }).click();
  await expect(page.getByText("Re: Cita para limpieza").first()).toBeVisible();
  await expect(page.getByText("Riesgo alto").first()).toBeVisible();
});

test("Borradores empty state after the only draft is approved", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  await sendScenario(page, "B01");
  const draft = await waitForDraft(page, (item) =>
    item.subject.includes("Reserva de limpieza dental"),
  );
  await page.goto(`/borradores/${draft.id}`);
  await page.getByRole("button", { name: "Aprobar y enviar" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "Aprobar y enviar" }).click();
  await expect(page.getByText("Borrador aprobado y enviado").first()).toBeVisible();

  await expect(page.getByText("No hay borradores pendientes")).toBeVisible();
  await expect(page.getByRole("button", { name: "Abrir el simulador" })).toBeVisible();
});

test("Borradores shows loading, error and layout without horizontal scroll", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);
  const mock = problem(500, "server_error");
  await page.route(/\/api\/v1\/drafts\?/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.fulfill(mock);
  });
  await page.goto("/borradores");
  await expect(page.getByTestId("skeleton").first()).toBeVisible();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.unroute(/\/api\/v1\/drafts\?/);
  await page.getByRole("button", { name: "Reintentar" }).click();
  await expect(page.getByText("No hay borradores pendientes")).toBeVisible();

  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await expectNoSeriousViolations(page);
});
