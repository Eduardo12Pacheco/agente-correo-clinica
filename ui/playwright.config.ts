import { defineConfig, devices } from "@playwright/test";

const PORT = 23090;
const BASE_URL = `http://127.0.0.1:${PORT}`;

const captureSpecs = ["**/capture.spec.ts", "**/visual.spec.ts"];

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: {
    timeout: 10_000,
    toHaveScreenshot: { animations: "disabled", caret: "hide", maxDiffPixelRatio: 0.002 },
  },
  reporter: [["list"], ["html", { open: "never" }]],
  snapshotPathTemplate: "./e2e/__screenshots__/{projectName}/{arg}{ext}",
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
  },
  projects: [
    {
      name: "chromium-light",
      testIgnore: captureSpecs,
      use: { ...devices["Desktop Chrome"], colorScheme: "light" },
    },
    {
      name: "chromium-dark",
      testIgnore: captureSpecs,
      use: { ...devices["Desktop Chrome"], colorScheme: "dark" },
    },
    {
      name: "chromium",
      testMatch: ["**/visual.spec.ts"],
      use: { ...devices["Desktop Chrome"], colorScheme: "light" },
    },
    {
      name: "chromium-capture",
      testMatch: ["**/capture.spec.ts"],
      use: { ...devices["Desktop Chrome"], colorScheme: "light" },
    },
  ],
  outputDir: "test-results",
});
