/**
 * Pictures of the first screen for the look check: node tools/look.ts <folder> [day evening unfold phone small]
 * The server has to run. Every picture comes from the real page.
 */
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'

import { launch, settled, SITE } from './browser.ts'

const [folder = '../.shots', ...wanted] = process.argv.slice(2)
const names = wanted.length ? wanted : ['day', 'evening', 'unfold', 'phone', 'small']
mkdirSync(folder, { recursive: true })
const browser = await launch()

async function shot(name: string, width: number, height: number, light: string, more: { unfold?: boolean; ratio?: number; phone?: boolean } = {}): Promise<void> {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: more.ratio ?? 1, hasTouch: Boolean(more.phone) })
  await context.addCookies([{ name: 'light', value: light, url: SITE }])
  const page = await context.newPage()
  if (more.unfold) await page.clock.install()
  page.on('console', (message) => { if (message.type() !== 'log') console.log(`${name}: ${message.text()}`) })
  page.on('pageerror', (error) => console.log(`${name}: ${error.message}`))
  await page.goto(`${SITE}/?lab`)
  if (more.phone) await page.locator('[data-stage]').dispatchEvent('pointerdown')
  await page.waitForSelector('.is-ready', { timeout: 9000 })
  if (more.unfold) {
    // The clock of the page is stopped, so the picture shows an exact moment of the movement.
    await settled(page)
    await page.clock.pauseAt(new Date(Date.now() + 60_000))
    await page.evaluate(() => {
      const { stage } = window as unknown as { stage: { pieces: never[]; show: (pieces: never[], more: object) => void } }
      const { pieces } = stage
      stage.show([], { instantly: true })
      stage.show(pieces, {})
    })
    for (let i = 0; i < 44; i++) await page.clock.runFor(16)
    await page.screenshot({ path: join(folder, `${name}.png`) })
  } else {
    await settled(page)
    await page.screenshot({ path: join(folder, `${name}.png`), fullPage: Boolean(more.phone) })
  }
  const facts = await page.evaluate(() => {
    const { stage } = window as unknown as { stage: { drawCalls: number; graphicsCard: string } }
    return `${stage.drawCalls} draw calls on ${stage.graphicsCard}`
  })
  console.log(`${name}: ${facts}`)
  await context.close()
}

if (names.includes('day')) await shot('day', 1600, 1200, 'day')
if (names.includes('evening')) await shot('evening', 1600, 1200, 'evening')
if (names.includes('unfold')) await shot('unfold', 1600, 1200, 'day', { unfold: true })
if (names.includes('phone')) await shot('phone', 390, 844, 'day', { phone: true, ratio: 2 })
if (names.includes('wide')) await shot('wide', 1920, 1080, 'day')
if (names.includes('laptop')) await shot('laptop', 1440, 900, 'day')
if (names.includes('flat')) await shot('flat', 1536, 730, 'day')
if (names.includes('close')) {
  // The same picture at double size, to judge paper edges, folds and people.
  for (const light of ['day', 'evening']) {
    await shot(`double-${light}`, 1600, 1200, light, { ratio: 2 })
    const page = await browser.newPage({ viewport: { width: 1500, height: 1000 } })
    const { readFileSync } = await import('node:fs')
    const picture = readFileSync(join(folder, `double-${light}.png`)).toString('base64')
    for (const [part, x, y] of [['left', 0, 1180], ['middle', 860, 1350], ['right', 1580, 780]] as const) {
      await page.setContent(`<body style="margin:0;overflow:hidden"><img style="position:absolute;left:${-x}px;top:${-y}px" src="data:image/png;base64,${picture}">`)
      await page.screenshot({ path: join(folder, `close-${light}-${part}.png`) })
    }
    await page.close()
  }
}
if (names.includes('small')) {
  await shot('large', 1600, 1200, 'day')
  const page = await browser.newPage({ viewport: { width: 300, height: 225 } })
  const { readFileSync } = await import('node:fs')
  const picture = readFileSync(join(folder, 'large.png')).toString('base64')
  await page.setContent(`<body style="margin:0"><img width="300" height="225" src="data:image/png;base64,${picture}">`)
  await page.screenshot({ path: join(folder, 'small.png') })
}
await browser.close()
