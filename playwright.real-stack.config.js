import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./integration-tests",
  testMatch: "**/*.spec.js",
  outputDir: "test-results/client-shell-real-stack",
  timeout: 90000,
  expect: {
    timeout: 30000,
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  reporter: "list",
  use: {
    baseURL:
      process.env.BUILDSIGHT_INTEGRATION_FRONTEND_URL ||
      "http://127.0.0.1:5175",
    headless: true,
    viewport: { width: 1440, height: 1200 },
    // Automatic traces and screenshots can retain process-only credentials or
    // invitation URLs. Tests attach only explicit, redacted evidence instead.
    screenshot: "off",
    trace: "off",
    video: "off",
  },
  // Real-stack tests require separately started Django and Vite processes.
  // Deliberately omit webServer and every request-routing/mock facility.
});
