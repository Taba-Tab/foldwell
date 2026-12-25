import { readFile } from 'node:fs/promises'

import { accessible, expect, role, test } from './fixtures'

test('the owner reads the reports by pointer, by keyboard and as a table', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/reports')
  await expect(page.getByRole('heading', { name: 'Booked and paid' })).toBeVisible()
  await accessible(page, 'reports')

  // The arrow keys go from month to month, and the numbers are the same as in the table.
  const chart = page.getByRole('group', { name: /Booked and paid for each month/ })
  await chart.focus()
  const tip = page.locator('.columns-tip')
  const latest = await tip.locator('p').first().textContent()
  await page.keyboard.press('ArrowLeft')
  await expect(tip.locator('p').first()).not.toHaveText(latest!)
  const month = (await tip.locator('p').first().textContent())!
  const booked = (await tip.locator('b').first().textContent())!
  await page.getByRole('button', { name: 'As a table' }).click()
  await expect(page.getByRole('row', { name: new RegExp(month) })).toContainText(booked)
  await accessible(page, 'reports as a table')

  // The period stands in the address, so the link can be sent to somebody.
  await page.getByRole('button', { name: '3 months' }).click()
  await expect(page).toHaveURL(/months=3/)
  await expect(page.locator('.money-table tbody tr')).toHaveCount(3)

  await page.getByRole('button', { name: /Show all \d+ items/ }).click()
  await expect(page.locator('.busy-table tbody tr')).toHaveCount(46)
})

test('the owner takes the payments home, and the activity remembers it', async ({ page }) => {
  await role(page, 'owner')
  await page.goto('/office/reports')
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Payments', exact: true }).click()])
  expect(file.suggestedFilename()).toBe('foldwell-payments.csv')
  const text = await readFile(await file.path(), 'utf8')
  expect(text).toContain('Day,Time,Order,Customer,What,Charged,Taken back,Paid,Paid back,Reference')
  expect(text.split('\r\n').length).toBeGreaterThan(200)
  await page.goto('/office/activity?area=export')
  await expect(page.getByText('payments exported')).toBeVisible()
})
