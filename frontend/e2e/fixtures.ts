import AxeBuilder from '@axe-core/playwright'
import { type APIResponse, type Page, expect, test as base } from '@playwright/test'

/** What Firefox and WebKit say about themselves or about the test tool. None of it is about a mistake of the page. */
const NOISE = /Layout was forced before the page was fully loaded|Depth texture comparison requests|not cross-origin isolated because the Cross-Origin-Embedder-Policy|assets\/[\w-]+\.js was preloaded using link preload but not used/

/** Every test watches the console of the browser. `allowed`: messages that a test expects, for example without a signal. */
export const test = base.extend<{ allowed: RegExp; watch: void }>({
  allowed: [/^nothing$/, { option: true }],
  watch: [
    async ({ page, allowed }, use) => {
      const problems: string[] = []
      page.on('console', (message) => {
        if (message.type() !== 'error' && message.type() !== 'warning') return
        const text = `${message.text()} ${message.location().url}`
        if (!allowed.test(text) && !NOISE.test(text)) problems.push(`${message.type()}: ${text}`)
      })
      page.on('pageerror', (error) => problems.push(`exception: ${error.message}`))
      await use()
      expect(problems, 'browser console').toEqual([])
    },
    { auto: true },
  ],
})
export { expect }

/** Talks to the API as the person who sits in front of this page. */
export async function api(page: Page, path: string, data?: object): Promise<APIResponse> {
  if (!data) return page.request.get(`/api${path}`)
  const { csrf } = (await (await page.request.get('/api/session')).json()) as { csrf: string }
  const answer = await page.request.post(`/api${path}`, { data, headers: { 'X-CSRF-Token': csrf, Origin: new URL(test.info().project.use.baseURL!).origin } })
  expect(answer.ok(), `${path}: ${answer.status()} ${await answer.text()}`).toBe(true)
  return answer
}

export const role = (page: Page, name: 'visitor' | 'customer' | 'office' | 'crew' | 'owner') => api(page, '/demo/role', { role: name })

/** Moves the clock of the own copy to a minute of a day. */
export const clock = (page: Page, day: string, minute = 420) => api(page, '/demo/clock', { day, minute })

export const addDays = (day: string, count: number) => new Date(Date.parse(`${day}T00:00:00Z`) + count * 86_400_000).toISOString().slice(0, 10)

/** No problem that axe can find on the page as it is now. Movements have to be over, because a half-visible text has a wrong contrast. */
export async function accessible(page: Page, name: string): Promise<void> {
  await page.evaluate(async () => {
    for (let calm = 0; calm < 3;) {
      const running = document.getAnimations().filter((animation) => animation.playState === 'running' && Number.isFinite(animation.effect?.getComputedTiming().endTime))
      calm = running.length ? 0 : calm + 1
      await Promise.all(running.map((animation) => animation.finished.catch(() => null)))
      await new Promise(requestAnimationFrame)
    }
  })
  const look = () => new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
  let { violations } = await look().analyze()
  if (violations.some(({ id }) => id === 'target-size')) {
    // A bar at the lower edge always covers half of some button. Only what stays too small after scrolling is a mistake.
    await page.evaluate(() => scrollBy(0, 160))
    const small = new Set((await new AxeBuilder({ page }).withRules('target-size').analyze()).violations.flatMap(({ nodes }) => nodes.map((node) => node.target.join(' '))))
    violations = violations
      .map((one) => (one.id === 'target-size' ? { ...one, nodes: one.nodes.filter((node) => small.has(node.target.join(' '))) } : one))
      .filter(({ nodes }) => nodes.length)
    await page.evaluate(() => scrollBy(0, -160))
  }
  const problems = violations.map(({ id, help, nodes }) => `${id}: ${help}\n${nodes.slice(0, 4).map((node) => `    ${node.target.join(' ')}  ${node.failureSummary?.split('\n')[1] ?? ''}`).join('\n')}`)
  expect(problems, `accessibility of ${name}`).toEqual([])
}

/** Waits until the model stands still, all pictures are there and two more frames have passed. */
export async function settled(page: Page): Promise<void> {
  await page.waitForFunction(() => {
    const models = [...document.querySelectorAll<HTMLElement>('canvas')].filter((canvas) => canvas.offsetParent && canvas.closest('.is-ready, [data-model]'))
    return models.every((canvas) => canvas.dataset.paper === 'still') && [...document.images].every((image) => image.complete || image.loading === 'lazy') && document.fonts.status === 'loaded'
  }, null, { timeout: 30_000 })
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
}

interface Box { x: number; y: number; width: number; height: number }

/** Where the pen is while somebody signs, from 0 to 1: seven loops, the first one tall, and a last stroke. */
export function penAt(box: Box, share: number): { x: number; y: number } {
  const [angle, size] = [share * 14 * Math.PI, share < 0.16 ? 1 : 0.42 + 0.2 * Math.sin(share * 9)]
  const loops = size * Math.min(1, Math.max(0, (0.93 - share) * 14))
  return { x: box.x + box.width * (0.13 + share * 0.5 - 0.032 * Math.sin(angle) * loops), y: box.y + box.height * (0.63 - 0.24 * (1 - Math.cos(angle)) * loops) }
}

/** Draws a signature with the mouse. */
export async function drawSignature(page: Page): Promise<void> {
  const field = page.locator('.signature svg').first()
  await field.scrollIntoViewIfNeeded()
  const box = (await field.boundingBox())!
  await page.mouse.move(penAt(box, 0).x, penAt(box, 0).y)
  await page.mouse.down()
  for (let i = 1; i <= 70; i++) await page.mouse.move(penAt(box, i / 70).x, penAt(box, i / 70).y)
  await page.mouse.up()
}
