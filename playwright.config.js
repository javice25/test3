import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  timeout: 60000,
  expect: {
    timeout: 30000,
  },
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5174',
    headless: true,
    viewport: { width: 1440, height: 1200 },
    screenshot: 'only-on-failure',
    trace: 'on-first-retry',
  },
  webServer:
    process.env.PLAYWRIGHT_EXTERNAL_SERVER === '1'
      ? undefined
      : {
          command:
            'node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5174 --strictPort',
          port: 5174,
          reuseExistingServer: true,
          timeout: 120000,
        },
});
