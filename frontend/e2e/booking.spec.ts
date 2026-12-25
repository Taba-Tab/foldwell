/** The booking itself: every step can be used by everybody, at every size, and the focus is always in sight. */

import type { Page } from '@playwright/test'

import { accessible, expect, test } from './fixtures'
import { fillDetails, sign, writeSignature } from './walk'

/** Looks at a page on a wide screen, on a phone, and with letters of double size. 720 px at 200% is what a window of 1440 px shows. */
async function everywhere(page: Page, name: string): Promise<void> {
  for (const [width, height] of [[1440, 900], [720, 450], [375, 740]] as const) {
    await page.setViewportSize({ width, height })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${name} at ${width} px`).toBeLessThanOrEqual(0)
    await accessible(page, `${name} at ${width} px`)
  }
  await page.setViewportSize({ width: 1440, height: 900 })
}

test('every step of a booking is accessible', async ({ page }) => {
  test.setTimeout(150_000)
  await page.goto('/')
  await page.getByRole('link', { name: 'Book this plan' }).click()
  await expect(page.getByRole('heading', { name: 'Who are we building for?' })).toBeVisible()
  await everywhere(page, 'details')
  await fillDetails(page)
  await everywhere(page, 'contract')
  await writeSignature(page)
  await sign(page)
  const pay = page.getByRole('button', { name: /^Pay \$/ })
  await expect(pay).toBeVisible()
  await everywhere(page, 'payment')
  await pay.click()
  await expect(page.getByText('Test payment. No money moves.')).toBeVisible()
  await everywhere(page, 'test payment page')
  await page.getByRole('button', { name: /^Pay \$/ }).click()
  await expect(page.getByRole('heading', { name: /is yours/ })).toBeVisible()
  await everywhere(page, 'thank you')
  await page.getByRole('link', { name: 'Open my event' }).click()
  await expect(page.locator('.event-sheet')).toBeVisible()
  await everywhere(page, 'event')
})

test('the tour can be used by everybody', async ({ page }) => {
  await page.goto('/tour')
  await everywhere(page, 'tour')
})

/** Presses Tab and looks at the thing that has the focus: is there a line around it, and does nothing cover it? */
async function walkByTab(page: Page, steps: number): Promise<string[]> {
  const wrong: string[] = []
  for (let i = 0; i < steps; i++) {
    await page.keyboard.press('Tab')
    const problem = await page.evaluate(async () => {
      const it = document.activeElement as HTMLElement
      if (!it || it === document.body) return ''
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
      const name = `${it.tagName} ${it.className} "${(it.getAttribute('aria-label') ?? it.textContent ?? '').trim().slice(0, 40)}"`
      // The line may be drawn around the thing itself, around its label, or around the part that shows it.
      const around = [it, it.closest('label'), it.parentElement, it.nextElementSibling].filter((one) => one !== null)
      const hasLine = around.some((one) => { const { outlineStyle, outlineWidth, boxShadow, borderColor } = getComputedStyle(one); return (outlineStyle !== 'none' && parseFloat(outlineWidth) >= 2) || (one === it && it.matches('g, svg *') && borderColor !== '') || boxShadow.includes('0px 0px 0px 3px') })
      if (!hasLine) return `${name}: no line`
      const { left, top, width, height } = it.getBoundingClientRect()
      if (!width || !height) return ''
      // At least one point of it must be free. A fixed bar must not cover all of it.
      const points = [[0.5, 0.5], [0.1, 0.5], [0.9, 0.5], [0.5, 0.15], [0.5, 0.85]].map(([x, y]) => document.elementFromPoint(left + width * x!, top + height * y!))
      return points.some((found) => found && (it.contains(found) || found.contains(it) || found.closest('label')?.contains(it))) ? '' : `${name}: covered or outside at ${Math.round(left)}, ${Math.round(top)}`
    })
    if (problem) wrong.push(problem)
  }
  return wrong
}

for (const [name, path, who, steps] of [
  ['the home page', '/', 'visitor', 45], ['an item page', '/rentals/tents/tent-40-by-60-ft', 'visitor', 40], ['the planner', '/plan', 'visitor', 60],
  ['the portal', '/portal', 'customer', 25], ['the office', '/office', 'office', 45], ['the trucks', '/office/trucks', 'office', 45], ['the crew view', '/crew', 'crew', 18],
] as const) {
  test(`the focus is always in sight: ${name}`, async ({ page }) => {
    test.setTimeout(90_000)
    if (who !== 'visitor') await page.request.post('/api/demo/role', { data: { role: who } })
    for (const [width, height] of [[1440, 900], [390, 700]] as const) {
      await page.setViewportSize({ width, height })
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
      await expect(page.getByText('One moment.')).toHaveCount(0)
      expect(await walkByTab(page, steps), `${name} at ${width} px`).toEqual([])
    }
  })
}
