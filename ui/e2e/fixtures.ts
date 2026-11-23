import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import type { ChildProcess } from "node:child_process";

import { expect, test as base } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";

export const REPO_ROOT = fileURLToPath(new URL("../..", import.meta.url));
const PORT = 23090;
const BASE_URL = `http://127.0.0.1:${PORT}`;
export const E2E_PASSWORD = "e2e-demo-password-123";

interface ServerHandle {
  home: string;
  process: ChildProcess;
}

async function waitForReady(timeoutMs = 90_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  let lastError = "";
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${BASE_URL}/api/v1/ready`);
      if (response.ok) {
        return;
      }
      lastError = `${response.status} ${await response.text()}`;
    } catch (error) {
      lastError = String(error);
    }
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  throw new Error(`Server did not become ready: ${lastError}`);
}

async function startServer(): Promise<ServerHandle> {
  const home = mkdtempSync(join(tmpdir(), "clinic-mail-e2e-"));
  const env = {
    ...process.env,
    CLINIC_HOME: home,
    CLINIC_ADMIN_PASSWORD: E2E_PASSWORD,
    CLINIC_EMBED_PROVIDER: "fake",
    PYTHON_KEYRING_BACKEND: "keyring.backends.fail.Keyring",
    E2E_PASSWORD,
  };
  const seed = spawnSync(
    "uv",
    ["run", "clinic-mail", "seed", "--demo-users", "--password-env", "E2E_PASSWORD"],
    { cwd: REPO_ROOT, env, encoding: "utf8", timeout: 180_000 },
  );
  if (seed.status !== 0) {
    throw new Error(`seed failed (${seed.status}): ${seed.stderr || seed.stdout}`);
  }

  const child = spawn("uv", ["run", "clinic-mail", "serve", "--port", String(PORT), "--model", "fake"], {
    cwd: REPO_ROOT,
    env,
    stdio: ["ignore", "pipe", "pipe"],
    detached: true,
  });
  let output = "";
  child.stdout?.on("data", (chunk: Buffer) => {
    output += chunk.toString();
  });
  child.stderr?.on("data", (chunk: Buffer) => {
    output += chunk.toString();
  });
  try {
    await waitForReady();
  } catch (error) {
    await stopServer({ home, process: child });
    throw new Error(`${String(error)}\n--- server output ---\n${output}`, { cause: error });
  }
  return { home, process: child };
}

async function stopServer(server: ServerHandle): Promise<void> {
  const { process: child, home } = server;
  if (child.pid && !child.killed) {
    try {
      process.kill(-child.pid, "SIGTERM");
    } catch {
      child.kill("SIGTERM");
    }
    await Promise.race([
      new Promise((resolve) => child.once("exit", resolve)),
      new Promise((resolve) => setTimeout(resolve, 10_000)),
    ]);
    if (child.exitCode === null) {
      try {
        process.kill(-child.pid, "SIGKILL");
      } catch {
        child.kill("SIGKILL");
      }
    }
  }
  rmSync(home, { recursive: true, force: true });
}

export const test = base.extend<{ freshServer: ServerHandle }, object>({
  // A fresh seeded CLINIC_HOME per test: corpus Message-IDs are fixed and
  // ingestion is idempotent, so a fixture can be sent only once per database.
  freshServer: [
    // eslint-disable-next-line no-empty-pattern
    async ({}, use) => {
      const server = await startServer();
      try {
        await use(server);
      } finally {
        await stopServer(server);
      }
    },
    { auto: true },
  ],
});

export { expect };

export async function login(page: Page, username = "recepcion"): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Usuario").fill(username);
  await page.getByLabel("Contraseña").fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Ingresar" }).click();
  await expect(page).toHaveURL(/\/bandeja$/);
}

export async function expectNoSeriousViolations(page: Page): Promise<void> {
  // Let 150 ms colour transitions settle so axe reads final (not blended) colours.
  await page.waitForTimeout(300);
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
    .analyze();
  const serious = results.violations.filter(
    (violation) => violation.impact === "serious" || violation.impact === "critical",
  );
  expect(
    serious.map((violation) => ({
      id: violation.id,
      impact: violation.impact,
      nodes: violation.nodes.map((node) => ({ target: node.target, summary: node.failureSummary, html: node.html, data: node.any.map((check) => check.data) })),
    })),
  ).toEqual([]);
}

/** CSRF token of the logged-in UI session (the client keeps it in memory). */
export async function csrfToken(page: Page): Promise<string> {
  const response = await page.request.get("/api/v1/auth/me");
  expect(response.ok()).toBeTruthy();
  const body = (await response.json()) as { csrf_token: string };
  return body.csrf_token;
}

/** Send one corpus fixture through the simulator API. */
export async function sendScenario(page: Page, id: string): Promise<void> {
  const token = await csrfToken(page);
  const response = await page.request.post(`/api/v1/channels/simulator/scenarios/${id}/send`, {
    headers: { "X-CSRF-Token": token },
    data: {},
  });
  expect(response.status()).toBe(202);
}

/** Poll the thread list until a predicate matches. */
export async function waitForThread(
  page: Page,
  predicate: (thread: Record<string, unknown>) => boolean,
  params: Record<string, string> = {},
): Promise<Record<string, unknown>> {
  const query = new URLSearchParams(params).toString();
  const deadline = Date.now() + 15_000;
  let last: unknown = null;
  while (Date.now() < deadline) {
    const response = await page.request.get(`/api/v1/threads${query ? `?${query}` : ""}`);
    if (response.ok()) {
      const body = (await response.json()) as { items: Record<string, unknown>[] };
      const found = body.items.find(predicate);
      if (found) {
        return found;
      }
      last = body.items;
    }
    await page.waitForTimeout(300);
  }
  throw new Error(`thread not found; last=${JSON.stringify(last)}`);
}

/** GET a JSON endpoint with the logged-in session and return the parsed body. */
export async function getJson<T>(page: Page, path: string): Promise<T> {
  const response = await page.request.get(path);
  expect(response.ok()).toBeTruthy();
  return (await response.json()) as T;
}

export interface PatientRow {
  id: string;
  full_name: string;
  email: string;
}

export async function patientById(page: Page, id: string): Promise<PatientRow> {
  const body = await getJson<{ items: PatientRow[] }>(page, "/api/v1/patients?limit=200");
  const patient = body.items.find((item) => item.id === id);
  if (!patient) {
    throw new Error(`patient ${id} not found`);
  }
  return patient;
}

export interface DraftRow {
  id: string;
  thread_id: string;
  subject: string;
  status: string;
  flags: string[];
  flag_labels: string[];
  risk_level: string;
}

/** Poll the draft queue until a predicate matches. */
export async function waitForDraft(
  page: Page,
  predicate: (draft: DraftRow) => boolean,
  params: Record<string, string> = { status: "pending" },
): Promise<DraftRow> {
  const query = new URLSearchParams(params).toString();
  const deadline = Date.now() + 20_000;
  let last: unknown = null;
  while (Date.now() < deadline) {
    const response = await page.request.get(`/api/v1/drafts?${query}`);
    if (response.ok()) {
      const body = (await response.json()) as { items: DraftRow[] };
      const found = body.items.find(predicate);
      if (found) {
        return found;
      }
      last = body.items;
    }
    await page.waitForTimeout(300);
  }
  throw new Error(`draft not found; last=${JSON.stringify(last)}`);
}

/** Poll a thread detail until it holds at least `count` messages. */
export async function waitForMessages(
  page: Page,
  threadId: string,
  count: number,
): Promise<void> {
  const deadline = Date.now() + 20_000;
  let last = 0;
  while (Date.now() < deadline) {
    const response = await page.request.get(`/api/v1/threads/${threadId}`);
    if (response.ok()) {
      const body = (await response.json()) as { messages: unknown[] };
      last = body.messages.length;
      if (last >= count) {
        return;
      }
    }
    await page.waitForTimeout(300);
  }
  throw new Error(`thread ${threadId} never reached ${count} messages (last=${last})`);
}
