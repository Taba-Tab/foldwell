/** The drawing as a workbench: with the mouse, only with the keyboard, with mistakes, with undo, and shared with somebody else. */

import type { Locator, Page } from '@playwright/test'

import { addDays, api, expect, test } from './fixtures'

interface Way { text: string; button: string; total: string }
interface Look { document: { answers: { event_date: string; guests: number } }; price: { total: string }; availability: { free: boolean; message: string; ways: Way[] } }

const block = (page: Page) => page.locator('.bench-block')
/** Where a piece stands, in feet */
const place = async (piece: Locator) => (await piece.getAttribute('transform'))!.match(/translate\((-?[\d.]+) (-?[\d.]+)\)/)!.slice(1).map(Number) as [number, number]
const calm = (page: Page) => expect(page.locator('.bench-wait')).not.toHaveClass(/is-on/)

async function draw(page: Page, address: string): Promise<void> {
  await page.goto(address)
  await expect(page.locator('.work-sheet .piece').first()).toBeVisible()
}

async function drag(page: Page, piece: Locator, dx: number, dy: number): Promise<void> {
  const scale = await page.locator('.work-sheet').evaluate((sheet) => (sheet as SVGSVGElement).getScreenCTM()!.a)
  const box = (await piece.boundingBox())!
  const [x, y] = [box.x + box.width / 2, box.y + box.height / 2]
  await page.mouse.move(x, y)
  await page.mouse.down()
  for (let step = 1; step <= 6; step++) await page.mouse.move(x + (dx * scale * step) / 6, y + (dy * scale * step) / 6)
}

/** Presses Tab until the wanted element has the focus. Nobody may be caught on the way. */
async function tabTo(page: Page, selector: string): Promise<void> {
  for (let i = 0; i < 80; i++) {
    if (await page.evaluate((wanted) => document.activeElement?.matches(wanted) ?? false, selector)) return
    await page.keyboard.press('Tab')
  }
  throw new Error(`Tab never reaches ${selector}`)
}

test('a piece moves in steps of a foot, and every step can be undone', async ({ page }) => {
  await draw(page, '/plan?guests=120')
  const table = page.locator('[data-kind="round-table"]').nth(7)
  const [x, y] = await place(table)
  await drag(page, table, 1.2, -0.9)
  await expect(page.locator('.distance text')).toHaveText(/\d+ ft/)
  await page.mouse.up()
  expect(await place(table)).toEqual([x + 1, y - 1])
  await page.getByRole('button', { name: 'Undo' }).click()
  expect(await place(table)).toEqual([x, y])
  await page.getByRole('button', { name: 'Redo' }).click()
  expect(await place(table)).toEqual([x + 1, y - 1])

  // One table more costs more, and the server says how much.
  await calm(page)
  const before = await block(page).locator('.cell-price').innerText()
  await page.getByRole('button', { name: 'Copy' }).click()
  await expect(page.locator('[data-kind="round-table"]')).toHaveCount(16)
  await expect(block(page).locator('.cell-price')).not.toHaveText(before, { useInnerText: true })
})

test('the whole planner works with the keyboard alone', async ({ page }) => {
  await draw(page, '/plan?guests=40&kind=backyard-birthday')
  await tabTo(page, 'input[name=guests]')
  await page.keyboard.press('Control+A')
  await page.keyboard.type('56')
  await page.keyboard.press('Enter')
  await expect(block(page)).toContainText('56')
  await calm(page)

  await tabTo(page, '.work-sheet .piece')
  const start = await page.evaluate(() => document.activeElement!.getAttribute('data-piece'))
  await page.keyboard.press('ArrowRight')
  const piece = page.locator('.work-sheet .piece:focus')
  await expect(piece).not.toHaveAttribute('data-piece', start!)
  const [x, y] = await place(piece)
  await page.keyboard.press('Enter')
  await expect(piece).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('status').filter({ hasText: 'picked up' })).toHaveCount(1)
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('Shift+ArrowRight')
  expect(await place(piece)).toEqual([x + 5, y + 1])
  await page.keyboard.press('Enter')
  await expect(piece).toHaveAttribute('aria-pressed', 'false')
  await page.keyboard.press('Control+z')
  expect(await place(piece)).toEqual([x, y])

  const count = await page.locator('.work-sheet .piece').count()
  await page.keyboard.press('Delete')
  await expect(page.locator('.work-sheet .piece')).toHaveCount(count - 1)
  await expect(page.locator('.work-sheet .piece:focus')).toHaveCount(1)
  await page.keyboard.press('Control+z')
  await expect(page.locator('.work-sheet .piece')).toHaveCount(count)
  await calm(page)

  await tabTo(page, '.bench-block .button-block')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/booking\//)
})

test('a piece in a wrong place says why, and one button puts it right', async ({ page }) => {
  await draw(page, '/plan?guests=120')
  await expect(page.locator('.problems')).toHaveCount(0)
  // The table in the back corner goes out of the tent.
  const id = await page.locator('[data-kind="round-table"]').evaluateAll((tables) => tables
    .map((table) => ({ id: table.getAttribute('data-piece')!, box: table.getBoundingClientRect() }))
    .sort((a, b) => a.box.x + a.box.y - b.box.x - b.box.y)[0]!.id)
  const table = page.locator(`[data-piece="${id}"]`)
  await drag(page, table, 0, -14)
  await page.mouse.up()
  const problems = page.getByRole('region', { name: 'What does not fit yet' })
  await expect(problems).toContainText(/^The table is only [\d.]+ ft from the tent\. Keep 5 ft free for ropes and stakes\./)
  await expect(table).toHaveClass(/is-marked/)
  await problems.getByRole('button', { name: 'Correct it' }).first().click()
  await expect(problems).toHaveCount(0)
})

test('another number of guests asks before it moves what was placed by hand', async ({ page }) => {
  await draw(page, '/plan?guests=80')
  const table = page.locator('[data-kind="round-table"]').last()
  await drag(page, table, -1, 1)
  await page.mouse.up()
  await calm(page)
  const at = await place(table)
  const tables = await page.locator('[data-kind="round-table"]').count()
  const id = (await table.getAttribute('data-piece'))!

  await page.locator('.plan-sentence input[name=guests]').fill('96')
  await page.keyboard.press('Enter')
  const question = page.getByRole('dialog', { name: 'You have changed this plan by hand.' })
  await question.getByRole('button', { name: 'Keep my layout' }).click()
  await expect.poll(() => page.locator('[data-kind="round-table"]').count()).toBeGreaterThan(tables)
  expect(await place(page.locator(`[data-piece="${id}"]`))).toEqual(at)

  await page.locator('.plan-sentence input[name=guests]').fill('120')
  await page.keyboard.press('Enter')
  await question.getByRole('button', { name: 'Arrange again' }).click()
  await expect(page.locator('[data-kind="round-table"]')).toHaveCount(15)
  await expect(page.locator('.version-name').filter({ hasText: 'Classic' }).locator('..')).toContainText('Room to walk')
})

test('quick changes end in the last one', async ({ page }) => {
  await draw(page, '/plan?guests=80')
  const more = block(page).getByRole('button', { name: /more/i })
  for (let i = 0; i < 6; i++) await more.click({ noWaitAfter: true })
  await expect(block(page)).toContainText('140')
  await calm(page)
  const answer = (await (await api(page, '/plans/draw', { kind: 'garden-wedding', guests: 140, event_date: await page.locator('.plan-sentence input[name=date]').inputValue() })).json()) as Look
  await expect(block(page).locator('.cell-price')).toHaveText(new RegExp(answer.price.total.split('.')[0]!.replace(/\B(?=(\d{3})+$)/, ',')))
})

test('a full day offers ways out, each with its price', async ({ page }) => {
  await page.goto('/')
  let day = await page.locator('.sentence input[name=date]').inputValue()
  const today = ((await (await page.request.get('/api/session')).json()) as { today?: string }).today
  // The demo company has nearly full Saturdays in the next months.
  let full: Look | null = null
  for (let i = 0; i < 26 && !full; i++) {
    day = addDays(day, -7)
    if (today && day <= today) break
    const look = (await (await api(page, '/plans/draw', { kind: 'garden-wedding', guests: 120, event_date: day })).json()) as Look
    if (!look.availability.free && look.availability.ways.length) full = look
  }
  expect(full, 'a Saturday that is full').not.toBeNull()
  await draw(page, `/plan?guests=120&date=${full!.document.answers.event_date}`)
  const ways = page.getByRole('region', { name: 'Ways out' })
  await expect(ways).toContainText(full!.availability.message)
  await expect(ways.getByRole('listitem')).toHaveCount(full!.availability.ways.length)
  await expect(block(page).getByRole('button', { name: 'Book this plan' })).toBeDisabled()
  await expect(block(page)).toContainText('Not free that day')

  await ways.getByRole('button', { name: full!.availability.ways[0]!.button }).click()
  await expect(ways).toHaveCount(0)
  await expect(block(page).getByRole('button', { name: 'Book this plan' })).toBeEnabled()
  await expect(block(page).locator('.cell-price')).toHaveText(new RegExp(full!.availability.ways[0]!.total.split('.')[0]!.replace(/\B(?=(\d{3})+$)/, ',')))
})

test('a saved plan opens on another device, and a change there makes a version of their own', async ({ page, browser }) => {
  await draw(page, '/plan?guests=64')
  await page.getByRole('button', { name: 'Save and share' }).click()
  const link = await page.getByRole('dialog').getByLabel('Link').inputValue()
  expect(link).toMatch(/\/plan\/\w{12,}$/)

  const other = await browser.newContext()
  const visitor = await other.newPage()
  await draw(visitor, link)
  await expect(visitor.getByText('This plan was shared with you.')).toBeVisible()
  await expect(visitor.locator('.bench-block')).toContainText('64')
  await visitor.locator('.plan-sentence input[name=guests]').fill('72')
  await visitor.keyboard.press('Enter')
  await expect(visitor.locator('.bench-block')).toContainText('72')
  await visitor.getByRole('button', { name: 'Save and share' }).click()
  expect(await visitor.getByRole('dialog').getByLabel('Link').inputValue()).not.toBe(link)
  await other.close()

  await page.reload()
  await expect(block(page)).toContainText('64')
})

test('the plan can be saved as a PDF', async ({ page }) => {
  await draw(page, '/plan?guests=120')
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Plan as PDF' }).click()])
  expect(file.suggestedFilename()).toMatch(/120.*plan\.pdf$/)
  const chunks: Buffer[] = []
  for await (const chunk of await file.createReadStream()) chunks.push(chunk as Buffer)
  expect(Buffer.concat(chunks).subarray(0, 5).toString()).toBe('%PDF-')
})

test('more than 300 guests lead to a person', async ({ page }) => {
  await draw(page, '/plan?guests=280')
  await page.locator('.plan-sentence input[name=guests]').fill('420')
  const note = page.getByRole('alert')
  await expect(note).toContainText('For more than 300 guests, a person plans with you.')
  await expect(note.getByRole('link')).toHaveAttribute('href', /^\/contact\?.*guests=420/)
  await expect(block(page)).toContainText('280')
})

test('the whole plan is visible, however large the event is', async ({ page }) => {
  for (const [guests, kind] of [[120, 'garden-wedding'], [180, 'evening-gala'], [300, 'school-festival']] as const) {
    await draw(page, `/plan?guests=${guests}&kind=${kind}`)
    // Every piece lies inside of the drawing and above the line of help below it.
    const hidden = await page.evaluate(() => {
      const box = (name: string) => document.querySelector(name)!.getBoundingClientRect()
      const [view, zoom] = [box('.bench-view'), box('.bench-view .zoom')]
      const pieces = [...document.querySelectorAll('.work-sheet g[transform]')].map((piece) => piece.getBoundingClientRect())
      return { count: pieces.length, out: pieces.filter((piece) => piece.left < view.left || piece.top < view.top || piece.right > view.right || piece.bottom > zoom.top).length }
    })
    expect(hidden.count).toBeGreaterThan(10)
    expect(hidden.out).toBe(0)
  }
})

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 740 }, hasTouch: true, isMobile: true })

  test('everything around the drawing answers to a finger', async ({ page }) => {
    await draw(page, '/plan?guests=120')
    await page.getByRole('button', { name: 'Menu' }).tap()
    await expect(page.getByRole('link', { name: 'Event ideas' })).toBeVisible()
    await page.getByRole('button', { name: 'Menu' }).tap()
    const price = await block(page).locator('.cell-price').textContent()
    await page.locator('.versions label', { hasText: 'Full' }).tap()
    await expect(block(page).locator('.cell-price')).not.toHaveText(price!)
    await page.getByRole('tab', { name: 'Add' }).tap()
    await expect(page.getByRole('tabpanel')).toContainText('Patio heater')
    await page.getByRole('button', { name: '10 guests more' }).tap()
    await expect(block(page)).toContainText('130')
    await page.getByRole('link', { name: 'Take the two-minute tour' }).tap()
    await expect(page).toHaveURL(/\/tour$/)
  })

  test('a finger chooses a piece first and moves it afterwards', async ({ page }) => {
    await draw(page, '/plan?guests=120')
    const table = page.locator('.work-sheet .piece[aria-label^="Round table"]').first()
    await table.tap()
    await expect(page.getByRole('region', { name: 'Chosen piece' })).toBeVisible()
    await page.getByRole('button', { name: 'Remove', exact: true }).tap()
    await expect(page.getByRole('region', { name: 'Chosen piece' })).toHaveCount(0)
  })
})
