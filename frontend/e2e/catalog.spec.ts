/** The owner changes the catalog, and website and planner follow at once. */

import { fileURLToPath } from 'node:url'

import { accessible, expect, role, test } from './fixtures'

const PICTURE = fileURLToPath(new URL('../src/crew/sample.webp', import.meta.url))

test('a new chair is on the website, in the planner and in the price at once', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/catalog')
  await expect(page.getByText('46 items to rent.')).toBeVisible()
  await accessible(page, 'catalog')
  await page.getByRole('link', { name: 'Add an item' }).click()

  // The first try forgets the weight, and nothing that was typed is lost.
  await page.getByLabel('Name', { exact: true }).fill('Velvet chair')
  await page.getByLabel('Group').selectOption({ label: 'Chairs and sofas' })
  await page.getByLabel('We own').fill('200')
  await page.getByLabel('For the event, in dollars').fill('12.50')
  await page.getByLabel('Price of a new one').fill('120')
  await page.getByLabel('Width in ft').fill('1.6')
  await page.getByLabel('Depth in ft').fill('1.7')
  await page.getByLabel('Height in ft').fill('3.1')
  await page.getByLabel('Room in the truck, cu ft').fill('1.4')
  await page.getByLabel('Looks like').selectOption({ label: 'Wooden chiavari chair' })
  await page.getByRole('button', { name: 'Add this item' }).click()
  await expect(page.getByLabel('Weight in lb')).toBeFocused()
  await expect(page.getByText('Please fill this in.')).toBeVisible()
  await accessible(page, 'new item with a mistake')
  await page.getByLabel('Weight in lb').fill('11')
  await page.getByRole('button', { name: 'Add this item' }).click()

  await expect(page.getByRole('heading', { name: 'Velvet chair', level: 1 })).toBeVisible()
  await expect(page.locator('.history')).toContainText('added: Velvet chair, 200 pieces')
  await accessible(page, 'item')

  await page.goto('/rentals/chairs-and-sofas/velvet-chair')
  await expect(page.locator('.item-block')).toContainText('$12.50')
  await expect(page.locator('.item-block')).toContainText('200')

  // Ten guests sit at two tables. The new chair costs more than the one that the planner has chosen.
  await page.goto('/plan?guests=16&kind=garden-wedding')
  const total = page.locator('.title-block .cell-price dd').first()
  await expect(total).toContainText('$')
  const before = await total.innerText()
  await page.locator('[data-kind="round-table"]').first().click()
  await page.getByRole('combobox', { name: 'Chairs' }).selectOption({ label: 'Velvet chair' })
  await expect(total).not.toHaveText(before)
  await page.getByRole('tab', { name: 'Price' }).click()
  await expect(page.getByRole('row', { name: /Velvet chair/ }).first()).toContainText('12.50')
})

test('price, address and picture change without a developer', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/catalog/heater')
  await page.getByLabel('For the event, in dollars').fill('64')
  await page.getByLabel('Address on the website').fill('warm-tower')
  await expect(page.getByText('2 changes are not saved yet')).toBeVisible()
  await page.locator('.save-bar').getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved. New quotes use it from now on.')).toBeVisible()
  await expect(page.locator('.history')).toContainText('price: $58.00 → $64.00')

  await page.getByLabel('Use my own picture').setInputFiles(PICTURE)
  await expect(page.getByLabel('Another picture')).toBeAttached()
  const own = await page.locator('.item-looks img').getAttribute('src')
  expect(own).toContain('/api/files/')

  // The old address leads to the new one.
  await page.goto('/rentals/heaters-and-shade/patio-heater')
  await expect(page).toHaveURL(/heaters-and-shade\/warm-tower$/)
  await expect(page.locator('.item-block')).toContainText('$64')
  await expect(page.locator('.item-picture img')).toHaveAttribute('src', own!)
})

test('an item leaves the catalog and comes back', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/catalog/fan')
  await page.getByRole('button', { name: 'Take it out of the catalog' }).click()
  await expect(page.locator('.desk-lead')).toContainText('Not rented any more')
  await page.goto('/office/catalog?text=fan')
  await expect(page.getByText('No item fits.')).toBeVisible()
  await page.getByLabel('Also what we do not rent any more').check()
  await page.getByRole('link', { name: 'Standing fan' }).click()
  await page.getByRole('button', { name: 'Rent it again' }).click()
  await expect(page.locator('.desk-lead')).toContainText('In the catalog')
})

test('the office reads the catalog and changes nothing', async ({ page }) => {
  await role(page, 'office')
  await page.goto('/office/catalog/tent-40x60')
  await expect(page.getByText('$1,900.00')).toBeVisible()
  await expect(page.locator('form')).toHaveCount(0)
  await page.goto('/office/catalog')
  await expect(page.getByText('Only the owner can change items and prices.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Add an item' })).toHaveCount(0)
})
