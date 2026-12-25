/**
 * The frames of the short film, taken from the running application. The clock of the page is moved by hand, so every frame shows
 * exactly the right moment, however long it takes to draw.
 *
 *   npx playwright test -c tools/shots/config.ts film.shots      writes all frames to .frames (EVERY=30: only every 30th, for a quick look)
 *   node tools/film.ts                                          joins them to portfolio/film/foldwell.mp4
 */
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'

import type { Locator, Page } from '@playwright/test'

import { addDays, clock, expect, penAt, role, test } from '../../e2e/fixtures'
import { type Event, PALOMA, cell, customerSigns, fillDetails } from '../../e2e/walk'

const EVERY = Number(process.env.EVERY ?? 1)
const STEP = 1000 / 60

test.use({ viewport: { width: 1920, height: 984 }, allowed: /ERR_INTERNET_DISCONNECTED/ })

/** `x` and `y`: place of the pointer as a part of the width, `melt`: this frame grows out of the one before it */
interface Note { file: string; text: string; x: number; y: number; down: boolean; melt: boolean }

/** One shot: frames, the words below them, and the place of the pointer */
class Shot {
  private notes: Note[] = []
  private text = ''
  private at = { x: 1100, y: 1040 }
  private down = 0
  private melts = false
  private count = 0
  private readonly folder: string

  constructor(private readonly page: Page, name: string) {
    this.folder = `../.frames/${name}`
    rmSync(this.folder, { recursive: true, force: true })
    mkdirSync(this.folder, { recursive: true })
  }

  say(text: string): void { this.text = text }

  /** The next frame does not jump but melts out of the last one, for day and evening. */
  melt(): void { this.melts = true }

  /** Films for some seconds. `act` runs before every frame and gets the seconds since the start of this part. */
  async roll(seconds: number, act?: (second: number) => Promise<unknown> | unknown): Promise<void> {
    const { page } = this
    await page.clock.pauseAt(await page.evaluate(() => Date.now() + 400))
    for (let frame = 0; frame < Math.round(seconds * 60); frame++) {
      await act?.(frame / 60)
      await page.clock.runFor(frame % 3 ? 17 : 16)
      await page.evaluate(paint, STEP)
      this.down = Math.max(0, this.down - 1)
      if (this.count++ % EVERY) continue
      const file = `${String(this.count).padStart(5, '0')}.jpg`
      await page.screenshot({ path: `${this.folder}/${file}`, type: 'jpeg', quality: 94 })
      const { width } = page.viewportSize()!
      this.notes.push({ file, text: this.text, x: this.at.x / width, y: this.at.y / width, down: this.down > 0, melt: this.melts })
      this.melts = false
    }
    await page.clock.resume()
  }

  /** The pointer glides to a button, rests for a moment, and presses it. */
  async press(target: Locator, seconds = 0.8): Promise<void> {
    await this.glide(target, seconds)
    this.down = 9
    await this.roll(0.08)
    await target.click()
  }

  async glide(target: Locator, seconds = 0.8): Promise<void> {
    const box = (await target.boundingBox())!
    const [from, to] = [{ ...this.at }, { x: box.x + box.width * 0.55, y: box.y + box.height * 0.6 }]
    await this.roll(seconds, async (second) => {
      const t = Math.min(1, second / (seconds * 0.85))
      const share = t * t * (3 - 2 * t)
      this.at = { x: from.x + (to.x - from.x) * share, y: from.y + (to.y - from.y) * share }
      await this.page.mouse.move(this.at.x, this.at.y)
    })
  }

  place(x: number, y: number): void { this.at = { x, y } }

  end(): void { writeFileSync(`${this.folder}/notes.json`, JSON.stringify(this.notes)) }
}

/** Moves everything that does not follow the clock of the page, and gives the moving model the soft light of a finished picture. */
function paint(step: number): void {
  const all = window as unknown as { moving?: Map<Animation, number>; stage?: { canvas: HTMLCanvasElement; added: number; add: () => void; reveal: (share: number) => void } }
  const moving = (all.moving ??= new Map<Animation, number>())
  for (const animation of document.getAnimations()) {
    if (!moving.has(animation)) moving.set(animation, 0)
    animation.pause()
  }
  for (const [animation, time] of moving) {
    const end = Number(animation.effect?.getComputedTiming().endTime ?? 0)
    if (time + step >= end) { animation.finish(); moving.delete(animation) }
    else { animation.currentTime = time + step; moving.set(animation, time + step) }
  }
  const { stage } = all
  if (stage && stage.canvas.getBoundingClientRect().bottom > 0 && stage.added < 40) {
    stage.added = 0
    while (stage.added < 40) stage.add()
    stage.reveal(1)
    stage.added = 0
  }
}

/** Everything folds flat. Then the lines are drawn first, and the event stands up on them. */
function fold(isUp: boolean): void {
  interface Actor { fold: number; to: number; x: number; tent: boolean; again: number | null }
  const { stage } = window as unknown as { stage: {
    pieces: unknown[]; measures: unknown[]; linesUntil: number; restart: () => void
    drawing: { drawn: Map<string, unknown>; show: (...all: unknown[]) => void }
    crowd: { roof: number; actors: Map<string, Actor>; changed: Set<string>; aim: (actor: Actor, to: number, begin: number, lasts: number) => void }
  } }
  const now = performance.now() / 1000
  const actors = [...stage.crowd.actors.values()]
  const left = Math.min(...actors.map(({ x }) => x))
  for (const actor of actors) {
    if (!isUp) {
      const goal = actor.to
      stage.crowd.aim(actor, 0, now, 0.66)
      actor.again = goal
      continue
    }
    const goal = actor.tent ? stage.crowd.roof : 1
    actor.fold = 0
    actor.again = null
    stage.crowd.aim(actor, goal, now + (actor.tent ? 1.5 : 1.05 + (actor.x - left) / 90), actor.tent ? 2.1 : 0.75)
  }
  if (isUp) {
    stage.drawing.drawn.clear()
    stage.drawing.show(stage.pieces, stage.measures, now - 0.12, null, false)
  }
  stage.linesUntil = now + 2
  stage.restart()
}

const turn = (page: Page, by: number) => page.evaluate((degrees) => (window as unknown as { stage: { look: (view: { turn: number }) => void } }).stage.look({ turn: degrees }), by)
const isStill = (page: Page) => page.waitForFunction(() => 'stage' in window && document.querySelector<HTMLElement>('[data-stage] canvas')?.dataset.paper === 'still', null, { timeout: 60_000 })

test('first', async ({ page }) => {
  test.setTimeout(1_500_000)
  await page.clock.install()
  await page.goto('/?lab=1')
  await page.waitForFunction(() => 'stage' in window)
  await page.waitForTimeout(3500)
  await page.locator('.sentence input[name=guests]').fill('80')
  await expect(page.locator('[data-field="tent"]')).toContainText('30')
  await page.locator('.sentence input[name=guests]').blur()
  await page.waitForTimeout(2500)
  await isStill(page)
  const shot = new Shot(page, '1-first')
  shot.place(1700, 700)
  shot.say('An event, drawn to scale.')
  const folds: [second: number, isUp: boolean][] = [[1, false], [1.68, true]]
  await shot.roll(6.8, async (second) => {
    if (folds.length && second >= folds[0]![0]) await page.evaluate(fold, folds.shift()![1])
    await turn(page, 0.01)
  })
  shot.say('80 guests become 120. Tent, tables, price and stock follow.')
  const more = page.locator('.title-block [data-step="10"], .title-block [data-step="+10"], .title-block [data-step="5"], .title-block [data-step="1"]').last()
  await shot.glide(more, 0.7)
  while (Number(await page.locator('.sentence input[name=guests]').inputValue()) < 120) {
    await more.click()
    await shot.roll(0.16)
  }
  await shot.roll(3.6, () => turn(page, 0.012))
  shot.say('The same event in the evening.')
  await shot.glide(page.locator('.light-switch'), 0.8)
  shot.melt()
  await shot.press(page.locator('.light-switch'), 0.02)
  await shot.roll(3.2, () => turn(page, 0.012))
  shot.end()
})

test.describe('the working screens, a little closer', () => {
test.use({ viewport: { width: 1280, height: 656 }, deviceScaleFactor: 1.5 })
test('story', async ({ page }) => {
  test.setTimeout(1_800_000)
  await page.clock.install()
  await page.goto('/')
  await page.locator('[data-book]').click()
  await expect(page).toHaveURL(/\/booking\//)
  await fillDetails(page)
  await page.getByLabel('Type your full name').fill(PALOMA.name)
  await page.getByLabel('I have read the plan').check()

  const pay = new Shot(page, '2-pay')
  pay.say('The customer signs and pays the deposit. A test payment, no real money.')
  const field = page.locator('.signature svg').first()
  await field.evaluate((part) => part.scrollIntoView({ block: 'center' }))
  const box = (await field.boundingBox())!
  await page.mouse.move(penAt(box, 0).x, penAt(box, 0).y)
  await page.mouse.down()
  await pay.roll(1.7, async (second) => {
    const at = penAt(box, Math.min(1, second / 1.5))
    pay.place(at.x, at.y)
    await page.mouse.move(at.x, at.y)
  })
  await page.mouse.up()
  await pay.press(page.getByRole('button', { name: 'Sign the contract' }), 0.7)
  const deposit = page.getByRole('button', { name: /^Pay \$/ })
  await expect(deposit).toBeVisible()
  await pay.roll(0.5)
  await pay.press(deposit, 0.7)
  await expect(page.getByText('Test payment. No money moves.')).toBeVisible()
  await pay.roll(0.6)
  await pay.press(page.getByRole('button', { name: /^Pay \$/ }), 0.7)
  await expect(page.getByRole('heading', { name: /is yours/ })).toBeVisible()
  await page.waitForTimeout(700)
  await pay.roll(2.6)
  pay.end()

  // The rest is paid without the camera.
  await page.getByRole('link', { name: 'Open my event' }).click()
  await expect(page.locator('.event-sheet')).toBeVisible()
  const id = page.url().split('/').at(-1)
  const facts = (await (await page.request.get(`/api/portal/events/${id}`)).json()) as { delivery_day: string; pickup_day: string; number: number }
  const event: Event = { title: PALOMA.title, number: `F-${facts.number}`, page: page.url(), delivery: facts.delivery_day, pickup: facts.pickup_day, order: `/office/orders/${id}` }
  await page.getByRole('button', { name: /^Pay / }).first().click()
  await expect(page.getByText('Test payment. No money moves.')).toBeVisible()
  await page.getByRole('button', { name: /^Pay \$/ }).click()
  await expect(page.getByRole('heading', { name: 'Everything is paid.' })).toBeVisible()

  await clock(page, addDays(event.delivery, -1), 9 * 60)
  await role(page, 'office')
  await page.goto(`/office/trucks?day=${event.delivery}`)
  const board = page.getByRole('button', { name: new RegExp(event.title) }).first()
  await expect(board).toBeVisible()
  const truck = new Shot(page, '3-truck')
  truck.say('The order lands on a truck. The drawing knows its size and its weight.')
  truck.place(900, 800)
  await truck.roll(1)
  await truck.press(board, 0.7)
  const dialog = page.getByRole('dialog', { name: event.title })
  await expect(dialog).toContainText('Too heavy')
  await page.waitForTimeout(400)
  await truck.roll(1.8)
  await truck.press(page.getByRole('listitem').filter({ hasText: 'Crease' }).getByRole('button', { name: 'Put it here' }), 0.9)
  await expect(cell(page, 'Crease', event.delivery)).toContainText(event.title)
  await page.waitForTimeout(500)
  await truck.roll(1.9)
  truck.end()

  await cell(page, 'Crease', event.delivery).getByRole('button', { name: /Who drives/ }).click()
  for (const name of ['Dele Okoro', 'Marisol Vega']) await page.getByLabel(name).check()
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(cell(page, 'Crease', event.delivery)).toContainText('Dele, Marisol')

  await clock(page, event.delivery, 7 * 60)
  await role(page, 'crew')
  await page.goto('/crew')
  await page.getByRole('link', { name: new RegExp(event.title) }).click()
  await page.getByRole('button', { name: 'Tick all' }).click()
  await page.getByRole('button', { name: 'Everything is loaded' }).click()
  await expect(page.locator('.sync-strip').first()).toContainText('The office has everything')
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.getByRole('tab', { name: 'Plan' }).click()
  await page.waitForTimeout(5000)
  await page.setViewportSize({ width: 1440, height: 738 })
  await page.waitForTimeout(400)
  const signal = page.getByRole('switch', { name: /No signal/ })
  const crew = new Shot(page, '4-crew')
  crew.place(300, 640)
  crew.say('The crew delivers without a signal. The phone writes everything down.')
  await crew.roll(0.5)
  await crew.press(signal, 0.6)
  await crew.roll(0.4)
  await crew.press(page.getByRole('button', { name: 'We are leaving' }), 0.7)
  await crew.roll(0.7)
  await crew.press(page.getByRole('button', { name: 'We are there' }), 0.4)
  await crew.roll(0.7)
  await crew.press(page.getByRole('button', { name: 'It is set up' }), 0.4)
  await crew.roll(0.8)
  await crew.press(page.getByRole('tab', { name: 'Photos' }), 0.7)
  await crew.press(page.getByRole('button', { name: /sample picture/ }), 0.7)
  await expect(page.locator('.crew-photos img')).toBeVisible()
  await crew.roll(1.3)
  await customerSigns(page)
  crew.say('Back in town, everything arrives. Each report exactly once.')
  await expect(page.locator('.sync-strip').first()).toContainText('saved on this phone')
  await crew.press(signal, 0.8)
  await crew.roll(0.25)
  await expect(page.locator('.sync-strip').first()).toContainText('The office has everything', { timeout: 30_000 })
  await crew.roll(2.2)
  crew.end()

  await page.setViewportSize({ width: 1280, height: 656 })
  await role(page, 'office')
  await page.goto(event.order)
  await expect(page.locator('.desk-head')).toContainText('Set up')
  await page.waitForTimeout(600)
  const desk = new Shot(page, '5-office')
  desk.say('The office sees it: set up, with photo and signature.')
  await desk.roll(1)
  await desk.press(page.getByRole('link', { name: 'Delivery and pickup' }), 0.7)
  await expect(page.locator('.photos img')).toHaveCount(1)
  await page.waitForTimeout(500)
  await desk.roll(1)
  const way = await page.locator('.photos').evaluate((photos) => Math.max(0, photos.getBoundingClientRect().bottom - innerHeight + 24))
  desk.place(-100, -100)
  await desk.roll(2.8, (second) => page.evaluate((top) => scrollTo({ top, behavior: 'instant' }), way * (1 - Math.cos(Math.PI * Math.min(1, second / 1.2))) / 2))
  desk.end()
})
})

test('last', async ({ page }) => {
  test.setTimeout(1_500_000)
  await page.clock.install()
  await page.goto('/?lab=1')
  await page.waitForFunction(() => 'stage' in window)
  await page.waitForTimeout(3500)
  const roof = (open: number, instantly: boolean) => page.evaluate(([to, now]) => (window as unknown as { stage: { setRoof: (open: number, instantly: boolean) => void } }).stage.setRoof(to as number, now as boolean), [open, instantly] as const)
  await roof(1, true)
  await page.evaluate(() => (window as unknown as { stage: { look: (view: { turn: number }) => void } }).stage.look({ turn: -7 }))
  await page.waitForTimeout(2000)
  await isStill(page)
  const shot = new Shot(page, '6-last')
  shot.place(-100, -100)
  shot.say('#Foldwell')
  let isOpen = false
  await shot.roll(7, async (second) => {
    if (second > 0.5 && !isOpen) { isOpen = true; await roof(0.56, false) }
    if (second < 3.5) await turn(page, 7 / 210)
  })
  shot.end()
})
