/**
 * Stops the private database for real while the app is running, looks at what people see, and starts it again.
 *
 *   node tools/outage.ts        (the app must run on 8055)
 */
import { spawnSync } from 'node:child_process'

import { launch, SITE } from './browser.ts'

const script = (name: string) => spawnSync('powershell', ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', `../scripts/${name}.ps1`], { stdio: 'ignore' })
const PAGES = ['/', '/rentals', '/plan', '/office', '/crew']

const browser = await launch()
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await context.newPage()
await page.request.post(`${SITE}/api/demo/role`, { data: { role: 'office' }, headers: { Origin: SITE } })
const planner = await context.newPage()
await planner.goto(`${SITE}/plan?guests=120`)
await planner.locator('.work-sheet .piece').first().waitFor()

async function look(when: string): Promise<void> {
  console.log(when)
  for (const path of [...PAGES, '/api/health', '/api/office/today']) {
    const start = performance.now()
    const answer = await page.goto(SITE + path, { waitUntil: 'networkidle' }).catch((error: Error) => error)
    const words = (await page.locator('body').innerText()).replace(/\s+/g, ' ')
    console.log(`  ${path.padEnd(18)} ${answer instanceof Error ? answer.message.slice(0, 60) : answer?.status()}  ${Math.round(performance.now() - start)} ms  ${words.slice(0, 170)}`)
    if (!path.startsWith('/api') && process.argv.includes('pictures')) await page.screenshot({ path: `../.shots/outage-${when.startsWith('The') ? 'during' : 'after'}-${path.slice(1) || 'home'}.png` })
  }
}

script('db-stop')
await look('The database is stopped:')
await planner.getByRole('button', { name: '10 guests more' }).click()
await planner.waitForTimeout(8000)
console.log('  the open planner says:', (await planner.locator('[role=alert], .notice').allInnerTexts()).join(' | '))
if (process.argv.includes('pictures')) await planner.screenshot({ path: '../.shots/outage-planner.png' })
script('db-start')
const back = performance.now()
while (!(await page.request.get(`${SITE}/api/health`)).ok()) await new Promise((done) => setTimeout(done, 100))
console.log(`The database is back. The app answered again ${Math.round(performance.now() - back)} ms after the start, without a restart.`)
await look('Afterwards:')
await planner.getByRole('button', { name: '10 guests more' }).click()
await planner.waitForTimeout(3000)
console.log('  the open planner goes on:', (await planner.locator('.bench-block').innerText()).replace(/\s+/g, ' ').slice(0, 120), '|', (await planner.locator('[role=alert]').allInnerTexts()).join(' | '))
await browser.close()
