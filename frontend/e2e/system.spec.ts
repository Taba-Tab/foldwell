import { accessible, expect, role, test } from './fixtures'

test('the owner sees that everything runs, and nobody else gets there', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/system')
  await expect(page.getByRole('row', { name: /Stock and money/ })).toContainText('Everything adds up')
  await expect(page.getByRole('row', { name: /Payments/ })).toContainText('Simulator, no real money')
  await accessible(page, 'system')
  await role(page, 'office')
  await page.goto('/office')
  await expect(page.getByRole('link', { name: 'Orders' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'System' })).toHaveCount(0)
})
