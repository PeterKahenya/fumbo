import { defineConfig, devices } from "@playwright/test";

/** Whole journeys through a real browser, against the stack in `compose.e2e.yaml`. */
export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  // Every journey uses the same Fumbo, so they take turns.
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  // Runs go through the queue, a worker and the live log.
  timeout: 90_000,
  expect: { timeout: 20_000 },
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3200",
    timezoneId: "Africa/Nairobi",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "first start", testMatch: "spec-03-setup.spec.ts" },
    { name: "seed", testMatch: "seed.setup.ts", dependencies: ["first start"] },
    { name: "journeys", testIgnore: "spec-03-setup.spec.ts", dependencies: ["seed"] },
  ],
});
