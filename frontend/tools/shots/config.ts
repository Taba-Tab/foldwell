/** Real pictures of the running application, made with the same server and the same steps as the browser tests:
 *  npx playwright test -c tools/shots/config.ts [name] */
import tests from '../../playwright.config.ts'
import { defineConfig } from '@playwright/test'

export default defineConfig({
  ...tests,
  testDir: '.',
  testMatch: '*.shots.ts',
  outputDir: '../../test-results',
  timeout: 180_000,
  webServer: { ...(tests.webServer as object), command: `cd ../backend && ${(tests.webServer as { command: string }).command}`, cwd: '../..' } as typeof tests.webServer,
})
