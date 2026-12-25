import { defineConfig } from '@playwright/test'

const PORT = process.env.E2E_PORT ?? '8056'
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'
// Tests of the paper model must run on the real graphics card. One test checks that they do.
const args = ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist', '--force_high_performance_gpu', '--hide-scrollbars']

const MAIN = /(path|tour|planner|proof|inbox)\.spec\.ts/

export default defineConfig({
  testDir: 'e2e',
  outputDir: 'test-results',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: 5,
  reporter: [['list']],
  use: { baseURL: `http://127.0.0.1:${PORT}`, viewport: { width: 1440, height: 900 }, actionTimeout: 12_000, trace: 'retain-on-failure' },
  // Chrome runs everything. The main paths also run in the other two families: PLAYWRIGHT_BROWSERS_PATH=0 npx playwright test --project firefox --project webkit
  projects: [
    { name: 'chrome', use: { channel: 'chrome', launchOptions: { args } } },
    { name: 'firefox', use: { browserName: 'firefox' as const }, testMatch: MAIN },
    { name: 'webkit', use: { browserName: 'webkit' as const }, testMatch: MAIN },
  ].filter(({ name }) => name === 'chrome' || process.env.PLAYWRIGHT_BROWSERS_PATH === '0'),
  webServer: {
    command: `${python} -m scripts.e2e_server`,
    cwd: '../backend',
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 90_000,
  },
})
