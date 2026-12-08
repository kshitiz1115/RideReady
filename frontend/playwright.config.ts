import { defineConfig, devices } from '@playwright/test';

// Match the default API origin (localhost:8000) so SameSite=Lax refresh cookies
// are first-party during browser tests and survive reloads.
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:5173';

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  use: { baseURL, ...devices['Desktop Chrome'] },
  webServer: {
    command: 'npm run dev -- --host 127.0.0.1',
    url: baseURL,
    reuseExistingServer: !process.env.CI,
  },
});
