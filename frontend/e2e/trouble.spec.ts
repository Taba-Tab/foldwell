/** When something is missing: the graphics card, the server, the movement, or the other person who was faster. */

import type { Page } from '@playwright/test'

import { accessible, addDays, api, expect, role, settled, test } from './fixtures'
import { cell } from './walk'

const guests = (page: Page) => page.locator('.sentence input[name=guests]')

test.describe('without 3D', () => {
  test.use({ allowed: /WebGL|webgl|THREE/ })

  test('the first screen shows its picture, and after a change the drawing from above', async ({ page }) => {
    await page.addInitScript(() => {
      const original = HTMLCanvasElement.prototype.getContext
      HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...rest: unknown[]) {
        return kind.startsWith('webgl') ? null : (original as (...all: unknown[]) => unknown).call(this, kind, ...rest)
      } as typeof original
    })
    await page.goto('/')
    await expect(page.locator('[data-stage] img').first()).toBeVisible()
    await guests(page).fill('120')
    await expect(page.locator('[data-field="guests"]')).toHaveText('120')
    await expect(page.locator('[data-lines] svg')).toBeVisible()
    await accessible(page, 'the first screen without 3D')
    await page.goto('/plan')
    await expect(page.locator('.bench-block')).toBeVisible()
    await expect(page.locator('svg.plan-sheet').first()).toBeVisible()
  })

  test('a lost graphics card leaves the drawing, and the page goes on working', async ({ page }) => {
    await page.goto('/')
    await settled(page)
    await expect(page.locator('[data-stage].is-ready')).toHaveCount(1)
    await guests(page).fill('100')
    await expect(page.locator('[data-field="guests"]')).toHaveText('100')
    await page.locator('[data-stage] canvas').evaluate((canvas: HTMLCanvasElement) => canvas.getContext('webgl2')!.getExtension('WEBGL_lose_context')!.loseContext())
    await expect(page.locator('[data-stage].is-ready')).toHaveCount(0)
    await expect(page.locator('[data-lines] svg')).toBeVisible()
    await guests(page).fill('60')
    await expect(page.locator('[data-field="guests"]')).toHaveText('60')
  })
})

test.describe('with less movement', () => {
  test.use({ contextOptions: { reducedMotion: 'reduce' } })

  test('nothing folds, flies or counts, and every number is there at once', async ({ page }) => {
    await page.goto('/')
    await settled(page)
    await guests(page).fill('120')
    await expect(page.locator('[data-field="guests"]')).toHaveText('120')
    const moving = await page.evaluate(() => document.getAnimations().filter((one) => one.playState === 'running' && Number(one.effect?.getComputedTiming().duration) > 20).length)
    expect(moving).toBe(0)
    await expect(page.locator('[data-stage] canvas')).toHaveAttribute('data-paper', 'still', { timeout: 3_000 })
  })
})

test.describe('without an answer of the server', () => {
  test.use({ allowed: /ERR_FAILED|ERR_CONNECTION|503/ })

  test('the planner says so, keeps the plan, and goes on when the server is back', async ({ page }) => {
    await page.goto('/plan')
    const total = page.locator('.bench-block')
    await expect(total).toContainText('$')
    await page.route('**/api/**', (route) => route.abort())
    await page.getByRole('button', { name: '10 guests more' }).click()
    await expect(page.locator('.notice-act, [role=alert]').first()).toBeVisible()
    await expect(total).toContainText('$')
    await page.unroute('**/api/**')
    await page.getByRole('button', { name: '10 guests more' }).click()
    await expect(page.locator('.notice-act')).toHaveCount(0)
  })

  test('the office says so, and shows the list as soon as it can', async ({ page }) => {
    await role(page, 'office')
    await page.route('**/api/office/**', (route) => route.fulfill({ status: 503, json: { error: { code: 'down', message: 'The database does not answer. Please try again in a minute.' } } }))
    await page.goto('/office/orders')
    await expect(page.getByText('The database does not answer.')).toBeVisible({ timeout: 20_000 })
    await accessible(page, 'the office without an answer')
    await page.unroute('**/api/office/**')
    await page.getByRole('button', { name: /again/i }).click()
    await expect(page.locator('.list-table')).toBeVisible()
  })
})

test.describe('two people', () => {
  test.use({ allowed: /409/ })

  test('two people in one order: the second one sees what is new and loses nothing', async ({ page, browser, baseURL }) => {
    await role(page, 'office')
    await api(page, '/demo/start', {})
    const { orders } = (await (await page.request.get('/api/office/orders?state=booked&when=coming')).json()) as { orders: { id: number }[] }
    const path = `/office/orders/${orders[0]!.id}`
    const second = await browser.newContext({ baseURL, storageState: await page.context().storageState() })
    const other = await second.newPage()
    for (const one of [page, other]) {
      await one.goto(path)
      await one.getByRole('button', { name: 'Edit these details' }).click()
    }
    await page.getByLabel('Name of the event').fill('Renamed by the first person')
    await page.getByRole('button', { name: 'Save', exact: true }).click()
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Renamed by the first person')
    await other.getByLabel('Street and town').fill('77 Second Person Street')
    await other.getByRole('button', { name: 'Save', exact: true }).click()
    const dialog = other.getByRole('dialog')
    await expect(dialog).toContainText('Renamed by the first person')
    await expect(dialog.getByLabel('Street and town')).toHaveValue('77 Second Person Street')
    await accessible(other, 'news of a colleague')
    await second.close()
  })
})

// -------------------------------------------------------------- the truck board

interface Stop { id: number; title: string; day: string }
interface Board { trucks: { id: number; name: string }[]; trips: { truck_id: number; day: string; stops: Stop[] }[]; waiting: Stop[] }

/** A stop that has no truck yet, and a truck that is empty on its day */
async function freeStop(page: Page): Promise<{ stop: Stop; truck: string; board: Board }> {
  await role(page, 'office')
  let day = ''
  for (let week = 0; week < 12; week++) {
    const board = (await (await page.request.get(`/api/office/trucks${day && `?day=${day}`}`)).json()) as Board & { first: string; days: string[] }
    const stop = board.waiting[0]
    const truck = stop && board.trucks.find((one) => !board.trips.some((trip) => trip.truck_id === one.id && trip.day === stop.day && trip.stops.length))
    if (stop && truck) return { stop, truck: truck.name, board }
    day = addDays(board.first, 7)
  }
  throw new Error('No stop without a truck in the next twelve weeks')
}

test('a stop finds its truck with the keyboard alone', async ({ page }) => {
  const { stop, truck, board } = await freeStop(page)
  await page.goto(`/office/trucks?day=${stop.day}`)
  const card = page.locator(`[data-stop="${stop.id}"]`)
  await card.focus()
  await page.keyboard.press('Space')
  await expect(page.getByRole('status').filter({ hasText: 'picked up' })).toHaveCount(1)
  for (let step = 0; step < 12; step++) {
    if (await cell(page, truck, stop.day).locator(`[data-stop="${stop.id}"]`).count()) break
    await page.keyboard.press('ArrowDown')
  }
  await page.keyboard.press('Enter')
  await expect(cell(page, truck, stop.day)).toContainText(stop.title)
  await expect(page.getByRole('status').filter({ hasText: `is on ${truck}` })).toHaveCount(1)
  await expect(card).toBeFocused()
  await page.reload()
  await expect(cell(page, truck, stop.day)).toContainText(stop.title)
  expect(board.trucks.map((one) => one.name)).toContain(truck)
})

test('a stop is dragged to its truck with the mouse', async ({ page }) => {
  const { stop, truck } = await freeStop(page)
  await page.goto(`/office/trucks?day=${stop.day}`)
  const card = page.locator(`[data-stop="${stop.id}"]`)
  await card.scrollIntoViewIfNeeded()
  const from = (await card.boundingBox())!
  await page.mouse.move(from.x + 20, from.y + 12)
  await page.mouse.down()
  await page.mouse.move(from.x + 30, from.y + 40, { steps: 4 })
  // The truck may stand below the window. Near the edge the page moves along.
  const goal = cell(page, truck, stop.day)
  const place = async () => (await goal.boundingBox())!
  if ((await place()).y > 780) {
    await page.mouse.move(from.x + 30, 880, { steps: 8 })
    await expect.poll(async () => (await place()).y).toBeLessThan(780)
  }
  await page.mouse.move(from.x + 40, 700, { steps: 4 })
  const { x, y, width } = await place()
  await page.mouse.move(x + width / 2, y + 30, { steps: 8 })
  await page.mouse.up()
  await expect(page.getByRole('status').filter({ hasText: `is on ${truck}` })).toHaveCount(1)
  await page.reload()
  await expect(cell(page, truck, stop.day)).toContainText(stop.title)
})
