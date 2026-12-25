/** The office sees every email exactly as it arrives, but never a link that opens an account. */

import { accessible, api, expect, role, test } from './fixtures'

test.describe('one email', () => {
  // The frame of the email allows no scripts, also none of this test.
  test.use({ allowed: /Blocked script execution/ })

  test('the office finds an email, reads it and opens its order', async ({ page }) => {
    await role(page, 'office')
    await page.goto('/office/outbox')
    await expect(page.getByText('This demo sends none of them.')).toBeVisible()
    await page.getByLabel('Kind').selectOption('Confirmations')
    await page.getByLabel('Search emails').fill('wojcik')
    await page.getByRole('button', { name: 'Search', exact: true }).click()
    await expect(page).toHaveURL(/text=wojcik/)
    const letters = page.locator('.letters li')
    await expect(letters.first()).toContainText('Booked:')
    await expect(page.locator('.letters li').filter({ hasNotText: 'Wójcik' })).toHaveCount(0)
    const letter = page.frameLocator('.letters iframe')
    await expect(letter.getByText('Hello Katarzyna,')).toBeVisible()
    await expect(letter.getByRole('link', { name: 'See my event' })).toBeVisible()
    await accessible(page, 'emails')
    await page.getByRole('button', { name: 'As text' }).click()
    await expect(page.locator('.letters pre')).toContainText('Hello Katarzyna,')
    await page.getByRole('link', { name: 'Open the order' }).click()
    await expect(page).toHaveURL(/\/office\/orders\/\d+$/)
  })
})

test('a sign-in link stays between the app and the customer', async ({ page }) => {
  await page.goto('/')
  await api(page, '/portal/link', { email: 'ana.solis@example.com' })
  await role(page, 'office')
  await page.goto('/office/outbox?kind=sign_in')
  await expect(page.getByRole('button', { name: /Your link to your events/ })).toBeVisible()
  await expect(page.getByText('The link in this email opens an account. So only the person who got it can read it.')).toBeVisible()
  await expect(page.locator('.letters iframe, .letters pre')).toHaveCount(0)
})
