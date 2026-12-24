/** The public pages in a browser that runs no scripts at all. */

import { expect, test } from './fixtures'

test.use({ javaScriptEnabled: false })

test('the proof page explains everything and shows no dead button', async ({ page }) => {
  await page.goto('/proof')
  // The search by text leaves out everything inside of <noscript>, so the note is found by its place.
  const note = page.locator('noscript .notice')
  await expect(note).toBeVisible()
  await expect(note).toHaveText(/The buttons need JavaScript/)
  await expect(page.getByText('Why it holds')).toHaveCount(8)
  await expect(page.locator('main button:visible')).toHaveCount(0)
})
