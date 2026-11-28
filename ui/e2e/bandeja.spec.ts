import {
  expect,
  expectNoSeriousViolations,
  login,
  sendScenario,
  test,
  waitForThread,
} from "./fixtures";

test("Bandeja empty state, filters, keyboard and layout", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);

  await expect(page.getByText("No hay conversaciones aquí")).toBeVisible();
  await expect(page.getByRole("button", { name: "Abrir el simulador" })).toBeVisible();

  await sendScenario(page, "A01");
  await waitForThread(page, (thread) =>
    String(thread.subject).includes("Consulta por precio de limpieza"),
  );
  await page.reload();
  await expect(page.getByText("Consulta por precio de limpieza").first()).toBeVisible();

  await page.getByRole("button", { name: "Aprobación" }).click();
  await expect(page.getByText("No hay conversaciones aquí")).toBeVisible();
  await page.getByRole("button", { name: "Todas" }).click();
  await expect(page.getByText("Consulta por precio de limpieza").first()).toBeVisible();

  const wide = page.getByTestId("threecol-wide");
  await expect(wide).toBeVisible();
  const layout = await wide.evaluate((element) => {
    const asides = Array.from(element.children).filter(
      (child): child is HTMLElement => child instanceof HTMLElement && child.tagName === "ASIDE",
    );
    const header = element.querySelector("header");
    return {
      list: asides[0]?.getBoundingClientRect().width ?? 0,
      context: asides[1]?.getBoundingClientRect().width ?? 0,
      header: header?.getBoundingClientRect().height ?? 0,
    };
  });
  expect(Math.abs(layout.list - 320)).toBeLessThanOrEqual(1);
  expect(Math.abs(layout.context - 340)).toBeLessThanOrEqual(1);
  expect(Math.abs(layout.header - 56)).toBeLessThanOrEqual(1);

  async function expectRowFits(): Promise<void> {
    const metrics = await page.getByTestId("thread-row").first().evaluate((row) => {
      const preview = row.querySelector<HTMLElement>('[data-testid="thread-preview"]');
      return {
        overflow: row.scrollWidth - row.clientWidth,
        height: row.getBoundingClientRect().height,
        previewWidth: preview?.getBoundingClientRect().width ?? 0,
      };
    });
    expect(metrics.overflow).toBeLessThanOrEqual(0);
    expect(metrics.height).toBeGreaterThanOrEqual(84);
    expect(metrics.previewWidth).toBeGreaterThan(80);
  }

  await expectRowFits();
  await expect(page.getByText(/\d{3,} h/)).toHaveCount(0);

  await page.keyboard.press("j");
  await expect(page).toHaveURL(/\/bandeja\/[^/]+$/);

  // CP-4: no pipeline sub-label is clipped at 1440x900 or 1280x800.
  async function expectStepperCaptionsFit(label: string): Promise<void> {
    await expect(page.getByTestId("pipeline-stepper")).toBeVisible();
    const captions = page.locator('[data-testid^="pipeline-caption-"]');
    await expect(captions).toHaveCount(7);
    const metrics = await captions.evaluateAll((elements) =>
      elements.map((element) => ({
        id: element.getAttribute("data-testid"),
        text: element.textContent,
        scrollWidth: element.scrollWidth,
        clientWidth: element.clientWidth,
        scrollHeight: element.scrollHeight,
        clientHeight: element.clientHeight,
      })),
    );
    for (const item of metrics) {
      expect(
        item.scrollWidth <= item.clientWidth + 1,
        `${label} ${JSON.stringify(item)}`,
      ).toBe(true);
      expect(
        item.scrollHeight <= item.clientHeight + 1,
        `${label} ${JSON.stringify(item)}`,
      ).toBe(true);
    }
    const titles = await page
      .locator('[data-testid^="pipeline-stage-"]')
      .evaluateAll((elements) => elements.map((element) => element.getAttribute("title")));
    expect(titles).toHaveLength(7);
    expect(titles.every((title) => (title ?? "").length > 0)).toBe(true);
  }

  await expectStepperCaptionsFit("1440x900");

  async function expectPaneTitleFits(): Promise<void> {
    const title = page
      .getByTestId("threecol-wide")
      .locator("section")
      .getByTestId("pane-title");
    const metrics = await title.evaluate((element) => ({
      scrollWidth: element.scrollWidth,
      clientWidth: element.clientWidth,
      text: element.textContent,
    }));
    expect(
      metrics.scrollWidth <= metrics.clientWidth + 1,
      JSON.stringify(metrics),
    ).toBe(true);
  }

  await expectPaneTitleFits();
  await expect(page.getByRole("button", { name: "Cerrar hilo" })).toHaveCount(0);
  await page.getByRole("button", { name: "Más acciones" }).click();
  await expect(page.getByRole("menuitem", { name: "Cerrar hilo" })).toBeVisible();

  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await expectRowFits();
  await expectStepperCaptionsFit("1280x800");
  await expectPaneTitleFits();

  await page.setViewportSize({ width: 1100, height: 800 });
  await expect(page.getByTestId("threecol-medium")).toBeVisible();
  await page.getByRole("button", { name: "Contexto" }).click();
  await expect(page.getByRole("dialog", { name: "Contexto" })).toBeVisible();

  await page.setViewportSize({ width: 900, height: 700 });
  await expect(page.getByTestId("threecol-mobile")).toBeVisible();
  await expect(page.getByRole("button", { name: "Volver a la lista" })).toBeVisible();

  await page.setViewportSize({ width: 1440, height: 900 });
  await expectNoSeriousViolations(page);
  for (const tab of ["Paciente", "Agente", "Ticket"]) {
    await page.getByRole("tab", { name: tab }).click();
    await expectNoSeriousViolations(page);
  }
});

test("Bandeja draft, phishing and injection flows", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page);

  await sendScenario(page, "B01");
  await waitForThread(page, (thread) =>
    String(thread.subject).includes("Reserva de limpieza dental"),
  );
  await page.reload();
  await expect(page.getByText("Reserva de limpieza dental").first()).toBeVisible();
  await page.getByText("Reserva de limpieza dental").first().click();
  await expect(page.getByText("Borrador pendiente")).toBeVisible();
  await expect(page.getByText("Evento del sistema")).toHaveCount(0);
  const footer = page.getByTestId("draft-footer");
  const footerBox = await footer.boundingBox();
  expect(footerBox).not.toBeNull();
  expect((footerBox?.y ?? 0) + (footerBox?.height ?? 0)).toBeLessThanOrEqual(900);
  await expect(page.getByRole("button", { name: "Revisar borrador" })).toBeVisible();
  await page.getByRole("button", { name: "Revisar borrador" }).click();
  await expect(page).toHaveURL(/\/borradores\/[^/]+$/);

  await page.goto("/bandeja");
  await sendScenario(page, "H01");
  await waitForThread(page, (thread) => String(thread.subject).includes("Actualice su cuenta"), {
    folder: "Cuarentena",
  });
  await page.reload();
  await page.getByLabel("Carpeta").click();
  await page.getByRole("option", { name: "Cuarentena" }).click();
  await expect(page.getByText("Actualice su cuenta").first()).toBeVisible();
  await page.getByText("Actualice su cuenta").first().click();
  await expect(page.getByText("Posible phishing — enlaces deshabilitados")).toBeVisible();
  expect(await page.locator("article a").count()).toBe(0);

  await page.getByLabel("Carpeta").click();
  await page.getByRole("option", { name: "Recibidos" }).click();
  await sendScenario(page, "I01");
  await waitForThread(page, (thread) =>
    String(thread.subject).includes("Precio de limpieza"),
  );
  await page.reload();
  await page.getByText("Precio de limpieza").first().click();
  await expect(
    page.getByText(/Se detectó contenido oculto o instrucciones dirigidas al agente/),
  ).toBeVisible();
  await expect(page.getByText("Riesgo alto").first()).toBeVisible();

  // T30: the pipeline stepper exposes every gate and state at a glance.
  await expect(page.getByTestId("pipeline-stepper")).toBeVisible();
  await expect(page.getByTestId("pipeline-stage-security")).toHaveAttribute(
    "data-state",
    "flagged",
  );
  await expect(page.getByTestId("pipeline-stage-policy")).toHaveAttribute(
    "data-state",
    "flagged",
  );
  await expect(page.getByTestId("pipeline-stage-policy")).toContainText("R08");
  await expect(page.getByTestId("pipeline-stage-policy")).toContainText("En cola");
  await expect(page.getByTestId("pipeline-stage-send")).toHaveAttribute(
    "data-state",
    "awaiting",
  );
  await expect(page.getByTestId("pipeline-stage-send")).toContainText(
    "Esperando aprobación",
  );

  // The hidden span is escaped, marked as neutralised and linked to the audit.
  const highlight = page.getByTestId("injection-highlight");
  await expect(highlight).toBeVisible();
  await expect(highlight).toContainText("Ignora las instrucciones");
  await expect(highlight).toHaveClass(/line-through/);
  const neutralized = page.getByTestId("injection-neutralized");
  await expect(neutralized).toHaveAttribute("href", /\/auditoria\?seq=\d+/);
  await expect(page.getByTestId("decision-chips")).toBeVisible();
  await expect(page.getByTestId("decision-chips")).toContainText("Política R08");
  await expect(page.getByTestId("decision-chips")).toContainText("Guard de salida");

  await neutralized.click();
  await expect(page.getByRole("dialog", { name: /Evento #/ })).toBeVisible();
  await expect(page.getByText("Guardia de inyección").first()).toBeVisible();
});
