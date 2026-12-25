/**
 * Measures the built app on http://127.0.0.1:8055 (or on the address in SITE).
 *
 *   node tools/measure.ts load      transferred sizes and first pictures of the most important pages
 *   node tools/measure.ts frames    frame times of the paper model at 1920 x 1080 with 300 guests
 *   node tools/measure.ts answers   20 visitors at once: price, availability and drawings, and one new demo copy
 *
 * The limits per visitor must be high for "answers", because all 20 visitors have the same address.
 */
import type { Page } from '@playwright/test'

import { launch, settled, SITE } from './browser.ts'

const job = process.argv[2] ?? 'load'

/** Median, 95% and the longest of a list of times */
function report(name: string, times: number[], limit = 0): void {
  const sorted = [...times].sort((a, b) => a - b)
  const at = (share: number) => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * share))]!.toFixed(1)
  const slow = limit ? `   over ${limit} ms: ${times.filter((time) => time > limit).length}` : ''
  console.log(`${name.padEnd(34)} ${String(times.length).padStart(5)} times   median ${at(0.5)}   95% ${at(0.95)}   99% ${at(0.99)}   longest ${at(1)} ms${slow}`)
}

async function load(): Promise<void> {
  const browser = await launch()
  const kb = (size: number) => `${(size / 1024).toFixed(1)} KB`
  for (const [path, touch] of [['/', false], ['/', true], ['/rentals/tents/tent-40-by-60-ft', false], ['/plan', false], ['/portal', false], ['/office', false], ['/crew', false], ['/proof', false]] as const) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, ...(touch && { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 }) })
    const page = await context.newPage()
    await page.setContent('<h1>Ready</h1>')
    const client = await context.newCDPSession(page)
    await client.send('Network.enable')
    const urls = new Map<string, string>()
    const files: { url: string; size: number }[] = []
    client.on('Network.responseReceived', ({ requestId, response }) => urls.set(requestId, response.url))
    client.on('Network.loadingFinished', ({ requestId, encodedDataLength }) => files.push({ url: urls.get(requestId) ?? '', size: encodedDataLength }))
    await page.addInitScript(() => {
      const all = window as unknown as { largest: number; shift: number }
      all.largest = all.shift = 0
      new PerformanceObserver((list) => list.getEntries().forEach((entry) => { all.largest = entry.startTime })).observe({ type: 'largest-contentful-paint', buffered: true })
      new PerformanceObserver((list) => list.getEntries().forEach((entry) => { all.shift += (entry as unknown as { value: number }).value })).observe({ type: 'layout-shift', buffered: true })
    })
    await page.goto(SITE + path, { waitUntil: 'networkidle' })
    await page.waitForTimeout(800)
    const sum = (wanted: RegExp, without = /^$/) => files.filter(({ url }) => wanted.test(url) && !without.test(url)).reduce((total, { size }) => total + size, 0)
    const model = /\/paper-|\/Above-|three/
    const { largest, shift } = await page.evaluate(() => { const all = window as unknown as { largest: number; shift: number }; return { largest: all.largest, shift: all.shift } })
    console.log(`${(path + (touch ? ' (phone)' : '')).padEnd(34)} scripts ${kb(sum(/\.js$/, model)).padStart(9)}   3D ${kb(sum(new RegExp(`(${model.source}).*js$`))).padStart(9)}   styles ${kb(sum(/\.css$/)).padStart(8)}   fonts ${kb(sum(/\.woff2$/)).padStart(9)}   everything ${kb(sum(/./)).padStart(9)} in ${files.length} files   largest picture after ${Math.round(largest)} ms   shift ${shift.toFixed(3)}`)
    await context.close()
  }
  await browser.close()
}

interface Lab { stage: { look: (by: { turn?: number }) => void; setRoof: (open: number) => void; wave: () => void; drawCalls: number }; times: number[] }

/** Frame times while something moves for some seconds. Chrome may draw faster than 60 pictures a second here, so a frame counts as late after 25 ms. */
async function during(page: Page, name: string, move: () => Promise<unknown>): Promise<void> {
  await page.evaluate(() => {
    const lab = window as unknown as Lab
    lab.times = []
    let last = performance.now()
    const mine = lab.times
    const tick = (now: number) => { if (lab.times !== mine) return; mine.push(now - last); last = now; requestAnimationFrame(tick) }
    requestAnimationFrame(tick)
  })
  await move()
  const times = await page.evaluate(() => { const lab = window as unknown as Lab; const found = lab.times; lab.times = []; return found })
  report(name, times.slice(1), 25)
}

async function frames(): Promise<void> {
  const browser = await launch()
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } })
  await page.goto(`${SITE}/?lab=1`)
  await page.waitForFunction(() => 'stage' in window, null, { timeout: 30_000 })
  await page.locator('.sentence input[name=guests]').fill('300')
  await page.waitForFunction(() => document.querySelector('[data-field="guests"]')?.textContent === '300')
  await page.waitForTimeout(2500)
  await settled(page)
  console.log(await page.evaluate(() => {
    const gl = document.createElement('canvas').getContext('webgl2')!
    return String(gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info')!.UNMASKED_RENDERER_WEBGL))
  }))
  console.log(await page.evaluate(() => { const canvas = document.querySelector<HTMLCanvasElement>('[data-stage] canvas')!; return `${canvas.width} x ${canvas.height} pixels, pixel ratio ${devicePixelRatio}` }))
  await during(page, 'standing still, 300 guests', () => page.waitForTimeout(1500))
  await during(page, 'turning, 300 guests', () => page.evaluate(() => new Promise<void>((done) => {
    const { stage } = window as unknown as Lab
    const start = performance.now()
    const step = (now: number) => { stage.look({ turn: 0.6 }); if (now - start < 5000) requestAnimationFrame(step); else done() }
    requestAnimationFrame(step)
  })))
  await during(page, 'opening the roof', () => page.evaluate(async () => {
    const { stage } = window as unknown as Lab
    for (const roof of [0, 1, 0.56]) { stage.setRoof(roof); await new Promise((done) => setTimeout(done, 1600)) }
  }))
  await during(page, 'folding down and up', async () => { await page.evaluate(() => (window as unknown as Lab).stage.wave()); await page.waitForTimeout(3500) })
  await during(page, 'changing guests 300, 240, 180, 300', async () => {
    for (const guests of ['240', '180', '300']) { await page.locator('.sentence input[name=guests]').fill(guests); await page.waitForTimeout(2200) }
  })
  await page.evaluate(() => (window as unknown as Lab).stage.look({ turn: 1 }))
  await page.waitForTimeout(100)
  console.log(`Draw calls while turning, 300 guests: ${await page.evaluate(() => (window as unknown as Lab).stage.drawCalls)}`)
  await browser.close()
}

async function answers(): Promise<void> {
  const headers = { 'Content-Type': 'application/json', Origin: SITE }
  const kinds = ['garden-wedding', 'company-picnic', 'backyard-birthday', 'school-festival', 'conference-lunch', 'evening-gala']
  const day = new Date(Date.now() + 190 * 86_400_000)
  day.setUTCDate(day.getUTCDate() + ((6 - day.getUTCDay() + 7) % 7))
  const wish = (guests: number, kind = kinds[0]!) => ({ kind, guests, event_date: day.toISOString().slice(0, 10), zip: '92024' })
  async function timed(path: string, body: object, times: number[]): Promise<{ document: object }> {
    const start = performance.now()
    const answer = await fetch(`${SITE}/api${path}`, { method: 'POST', headers, body: JSON.stringify(body) })
    const found = await answer.json()
    if (!answer.ok) throw new Error(`${path}: ${answer.status} ${JSON.stringify(found).slice(0, 200)}`)
    times.push(performance.now() - start)
    return found as { document: object }
  }
  const known = kinds.slice(0, 1)
  await timed('/plans/draw', wish(100, known[0]), [])
  const [prices, drawings, large]: [number[], number[], number[]] = [[], [], []]
  for (let i = 0; i < 20; i++) await timed('/plans/draw', wish(300), large)
  report('drawing 300 guests, one visitor', large)
  // Somebody who plans changes something every second or two, and reads in between.
  await Promise.all(Array.from({ length: 20 }, async (_, visitor) => {
    await new Promise((done) => setTimeout(done, Math.random() * 1500))
    let plan = await timed('/plans/draw', wish(40 + visitor * 13), drawings)
    for (let turn = 0; turn < 20; turn++) {
      await new Promise((done) => setTimeout(done, 700 + Math.random() * 800))
      if (turn % 5 === 4) plan = await timed('/plans/draw', wish(40 + ((visitor * 13 + turn * 20) % 260)), drawings)
      else await timed('/plans/price', plan.document, prices)
    }
  }))
  report('price and free days, 20 visitors', prices)
  report('new drawings, 20 visitors', drawings)
  const burst: number[] = []
  const plan = await timed('/plans/draw', wish(120), [])
  for (let round = 0; round < 10; round++) await Promise.all(Array.from({ length: 20 }, () => timed('/plans/price', plan.document, burst)))
  report('the same, all 20 in one instant', burst)
  const copies: number[] = []
  for (let i = 0; i < 8; i++) {
    const start = performance.now()
    const answer = await fetch(`${SITE}/api/demo/start`, { method: 'POST', headers, body: '{}' })
    await answer.text()
    if (!answer.ok) throw new Error(`copy: ${answer.status}`)
    copies.push(performance.now() - start)
  }
  report('a new copy of the company', copies)
}

await { load, frames, answers }[job]!()
