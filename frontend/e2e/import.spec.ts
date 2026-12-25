/** A list from a spreadsheet: mistakes in plain words, the good rows in one step, and the way back. */

import { accessible, expect, role, test } from './fixtures'

test('ten mistakes are named, the good rows are imported, and the import is undone', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/catalog')
  await page.getByRole('link', { name: 'Import a list' }).click()
  await expect(page.getByRole('heading', { name: 'Two lists to try' })).toBeVisible()
  await accessible(page, 'import, start')
  await page.getByRole('button', { name: 'Try it A list with ten typical mistakes' }).click()

  await expect(page.getByRole('heading', { name: 'items-ten-mistakes.csv' })).toBeVisible()
  await expect(page.getByText('10 rows with a mistake')).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: "Children's stool" })).toContainText('Rate: Please write 4.50 with a point.')
  await expect(page.getByRole('row').filter({ hasText: 'Red carpet, 25 ft' })).toContainText('Category: We have no group Carpets.')
  await accessible(page, 'import, preview')
  await page.getByRole('button', { name: 'Only mistakes' }).click()
  await expect(page.locator('.import-table tbody tr')).toHaveCount(10)

  await page.getByRole('button', { name: 'Import 2 rows' }).click()
  await expect(page.getByText('1 new, 1 changed, 10 left out')).toBeVisible()
  await accessible(page, 'import, done')
  await page.goto('/rentals/chairs-and-sofas')
  await expect(page.getByRole('link', { name: 'Wooden bench, 6 ft' }).first()).toBeVisible()

  await page.goto('/office/catalog/import')
  await page.getByRole('link', { name: 'items-ten-mistakes.csv' }).click()
  await page.getByRole('button', { name: 'Undo this import' }).click()
  await expect(page.getByRole('dialog')).toContainText('1 new item disappears.')
  await accessible(page, 'import, undo')
  await page.getByRole('button', { name: 'Undo it' }).click()
  await expect(page.getByText('This import was undone.')).toBeVisible()
  await page.goto('/rentals/chairs-and-sofas')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Wooden bench, 6 ft' })).toHaveCount(0)
})

test('columns with unusual names are matched by hand, and a price from the list is on the website', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/catalog/import')
  await page.getByLabel('Choose a CSV file').setInputFiles({ name: 'prices.csv', mimeType: 'text/csv', buffer: Buffer.from('Thing;Our fee\nsofa;150\narmchair;eighty\n') })
  await expect(page.getByText('2 rows with a mistake')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Import 0 rows' })).toBeDisabled()
  await page.getByLabel(/^Code/).selectOption({ label: 'Thing (sofa)' })
  await expect(page.getByText('2 stay as they are')).toBeVisible()
  await page.getByLabel(/^Price \*/).selectOption({ label: 'Our fee (150)' })
  await expect(page.getByRole('row').filter({ hasText: 'sofa' })).toContainText('price: $145.00 → $150.00')
  await expect(page.getByRole('row').filter({ hasText: 'armchair' })).toContainText('Our fee: Please enter a number.')
  await page.getByRole('button', { name: 'Import 1 row' }).click()
  await expect(page.getByText('Imported.')).toBeVisible()
  await page.goto('/rentals/chairs-and-sofas/sofa-for-three')
  await expect(page.locator('.item-block')).toContainText('$150')
})

test.describe('an Excel file', () => {
  test.use({ allowed: /422 \(Unprocessable Content\)/ })
  test('is refused with the way to a CSV file', async ({ page }) => {
    await role(page, 'owner')
    await page.goto('/office/catalog/import')
    await page.getByLabel('Choose a CSV file').setInputFiles({ name: 'items.xlsx', mimeType: 'text/csv', buffer: Buffer.from('PK\x03\x04 a workbook') })
    await expect(page.getByText('This is an Excel file. In Excel, choose Save as and then CSV UTF-8.')).toBeVisible()
  })
})
