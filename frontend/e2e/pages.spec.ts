/** Every public page: readable for everybody by day and in the evening, not wider than a phone, and useful without scripts. */

import { accessible, expect, test } from './fixtures'

const PAGES = [
  '/', '/rentals', '/rentals/tents', '/rentals/tents/tent-40-by-60-ft', '/event-ideas', '/event-ideas/garden-wedding', '/areas', '/areas/encinitas', '/how-it-works',
  '/prices-and-terms', '/questions', '/questions?q=wind', '/contact', '/privacy', '/about-this-project', '/tour', '/proof', '/plan',
]

for (const path of PAGES) {
  test(`${path} is readable by day, in the evening and on a phone`, async ({ page, context, baseURL }) => {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
    await accessible(page, `${path} by day`)
    await context.addCookies([{ name: 'light', value: 'evening', url: baseURL! }])
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto(path)
    await expect(page.locator('html')).toHaveAttribute('data-light', 'evening')
    await accessible(page, `${path} on a phone in the evening`)
    const tooWide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    expect(tooWide, 'pixels wider than the phone').toBeLessThanOrEqual(0)
  })
}

test.describe('without scripts', () => {
  test.use({ javaScriptEnabled: false, allowed: /422/ })

  test('every page shows its words, its pictures and a way to go on', async ({ page }) => {
    for (const path of PAGES) {
      const answer = await page.goto(path)
      expect(answer!.status(), path).toBe(200)
      await expect(page.getByRole('heading', { level: 1 }), path).toBeVisible()
      expect((await page.locator('main').innerText()).length, path).toBeGreaterThan(100)
      expect(await page.locator('header nav a').count(), path).toBeGreaterThan(3)
    }
  })

  test('the contact form keeps every word after a mistake and then arrives', async ({ page }) => {
    await page.goto('/contact')
    await page.getByLabel('What do you plan?').fill('Do you also rent popcorn machines for a school party?')
    await page.locator('main form').getByRole('button', { name: /Send/ }).click()
    await expect(page.locator('#problem-text, main em[id^=problem]').first()).toBeVisible()
    await expect(page.getByLabel('What do you plan?')).toHaveValue(/popcorn/)
    await page.getByLabel('Your name').fill('Ravi Menon')
    await page.getByLabel('Email').fill('ravi.menon@example.com')
    await page.locator('main form').getByRole('button', { name: /Send/ }).click()
    await expect(page).toHaveURL(/sent|thank/)
  })

  test('a question finds its answer', async ({ page }) => {
    await page.goto('/questions')
    await page.locator('main form').getByRole('searchbox').or(page.locator('main form input[name=q]')).first().fill('What happens when it rains?')
    await page.keyboard.press('Enter')
    await expect(page).toHaveURL(/q=/)
    await expect(page.locator('main')).toContainText(/rain/i)
  })
})
