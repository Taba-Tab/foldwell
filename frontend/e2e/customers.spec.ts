/** The office looks after its customers, and the owner sees every change. */

import { accessible, expect, role, test } from './fixtures'

test('a customer is found, corrected and gets a new quote', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/customers')
  await expect(page.getByRole('link', { name: 'Aaliyah Brooks' })).toBeVisible()
  await accessible(page, 'customers')
  await page.getByLabel('Search customers').fill('solis')
  await page.getByRole('button', { name: 'Search' }).click()
  await page.getByRole('link', { name: 'Ana Solís' }).click()
  await expect(page.getByRole('heading', { name: 'Ana Solís', level: 1 })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Wedding of Ana and Mateo' })).toBeVisible()
  await accessible(page, 'customer')

  await page.getByLabel('Phone').fill('555')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('At least seven digits')).toBeVisible()
  await page.getByLabel('Phone').fill('(760) 555-0170')
  await page.getByLabel('Note for the team').fill('Prefers a call in the evening.')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved.')).toBeVisible()
  await expect(page.locator('.history')).toContainText('phone: (760) 555-0111 → (760) 555-0170')

  await page.goto('/office/activity')
  await expect(page.locator('.history li').first()).toContainText('Ingrid Solano Ana Solís,')
  await accessible(page, 'activity')
  await page.getByRole('button', { name: 'Customers and messages' }).click()
  await expect(page.locator('.history li').filter({ hasText: 'Prefers a call in the evening.' })).toBeVisible()
  await page.getByRole('link', { name: 'Ana Solís' }).first().click()

  await page.getByRole('link', { name: 'New quote for them' }).click()
  await page.getByRole('tab', { name: 'Customer' }).click()
  await expect(page.getByLabel('Email', { exact: true })).toHaveValue('ana.solis@example.com')
  await expect(page.getByLabel('Phone')).toHaveValue('(760) 555-0170')
})
