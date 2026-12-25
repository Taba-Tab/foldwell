import { launch, SITE } from './browser.ts'
const browser = await launch()
for (const path of (process.argv[2] ?? '/').split(',')) for (const size of [[390, 844], [412, 823]] as const) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 })
  const page = await context.newPage()
  await page.addInitScript(() => {
    new PerformanceObserver((list) => list.getEntries().forEach((entry) => {
      const e = entry as unknown as { value: number; startTime: number; sources: { node: HTMLElement | null; previousRect: DOMRect; currentRect: DOMRect }[] }
      console.log('SHIFT', e.value.toFixed(3), Math.round(e.startTime), JSON.stringify(e.sources.map((s) => [(s.node?.tagName ?? '?') + '.' + (s.node?.className ?? s.node?.textContent?.slice(0, 20)), Math.round(s.previousRect.y), Math.round(s.previousRect.height), Math.round(s.currentRect.y), Math.round(s.currentRect.height)])))
    })).observe({ type: 'layout-shift', buffered: true })
  })
  page.on('console', (m) => { if (m.text().startsWith('SHIFT')) console.log(path, size[0], m.text()) })
  await page.goto(SITE + path, { waitUntil: 'networkidle' }); await page.waitForTimeout(1000)
  await context.close()
}
await browser.close()
