/** The two-minute tour in a fresh browser: once by hand from the first to the last step, once with "Do it for me" on a phone. */

import type { Page } from '@playwright/test'

import { expect, test } from './fixtures'

const strip = (page: Page) => page.getByRole('region', { name: 'Two-minute tour' })
const next = (page: Page, name: string) => strip(page).getByRole('button', { name })

async function start(page: Page): Promise<void> {
  await page.goto('/')
  await page.getByRole('link', { name: 'Take the two-minute tour' }).click()
  await page.getByRole('button', { name: 'Start the tour' }).click()
  await expect(strip(page)).toContainText('Change 80 guests to 120')
}

test('the two-minute tour, every step by hand', async ({ page }) => {
  test.setTimeout(120_000)
  let number = ''

  await test.step('1. Draw: 80 guests become 120', async () => {
    await start(page)
    const tent = page.locator('[data-field="tent"]').first()
    await expect(tent).toHaveText('30 × 60 ft')
    await page.locator('[data-sentence] [name="guests"]').fill('120')
    await expect(tent).toHaveText('40 × 60 ft')
    await expect(strip(page)).toContainText('Tent, price and stock have followed the drawing.')
    await next(page, 'Next: book it').click()
  })

  await test.step('2. Book: details, contract, test payment', async () => {
    await expect(page).toHaveURL(/\/booking\//)
    await page.getByRole('button', { name: 'Fill in an example' }).click()
    await page.getByRole('button', { name: 'Go on to the contract' }).click()
    await page.getByRole('button', { name: 'Fill in name and signature' }).click()
    await page.getByLabel('I have read the plan').check()
    await page.getByRole('button', { name: 'Sign the contract' }).click()
    await page.getByRole('button', { name: /^Pay \$/ }).click()
    await expect(page.getByText('Test payment. No money moves.')).toBeVisible()
    await page.getByRole('button', { name: /^Pay \$/ }).click()
    await expect(strip(page)).toContainText(/F-\d+ is booked and paid/)
    number = /F-\d+/.exec((await strip(page).textContent())!)![0]
    await next(page, 'Next: the office').click()
  })

  await test.step('3. Truck: from the list of today onto a truck', async () => {
    await expect(strip(page)).toContainText(`${number} needs a truck`)
    const line = page.getByRole('listitem').filter({ hasText: number }).filter({ hasText: 'Delivery on' })
    await line.getByRole('link', { name: 'Put it on a truck' }).click()
    await page.getByRole('dialog').getByRole('listitem').filter({ hasText: 'Crease' }).getByRole('button', { name: 'Put it here' }).click()
    await expect(strip(page)).toContainText(`${number} is on Crease for tomorrow.`)
    await next(page, 'Next: the crew').click()
  })

  await test.step('4. Deliver without a signal', async () => {
    await expect(page).toHaveURL(/\/crew\/stops\//)
    const signal = page.getByRole('switch', { name: /No signal/ }).locator('visible=true')
    const phone = page.locator('.sync-strip')
    await signal.click()
    await page.getByRole('button', { name: 'Tick all' }).click()
    for (const name of ['Everything is loaded', 'We are leaving', 'We are there', 'It is set up']) await page.getByRole('button', { name }).click()
    await page.getByRole('tab', { name: 'Photos' }).click()
    await page.getByRole('button', { name: /sample picture/ }).click()
    await page.getByRole('button', { name: 'Customer signs' }).click()
    await page.getByRole('button', { name: 'Done, all signed' }).click()
    await expect(phone).toContainText('saved on this phone')
    await expect(next(page, 'Do it for me')).toBeVisible()
    await signal.click()
    await expect(phone).toContainText('The office has everything', { timeout: 20_000 })
    await expect(strip(page)).toContainText('The office has every report of the delivery, each one once.')
    await next(page, 'Next: back to the office').click()
  })

  await test.step('5. Look back: photo, signature and money', async () => {
    await expect(page).toHaveURL(/\/office\/orders\/\d+#road/)
    await expect(page.locator('.desk-head')).toContainText('Set up')
    await expect(page.locator('.photos img')).toHaveCount(1)
    await page.getByRole('link', { name: 'Money and papers' }).click()
    const ledger = page.locator('.statement')
    await expect(ledger.locator('.entry-charge')).toHaveCount(1)
    await expect(ledger.locator('.entry-payment')).toHaveCount(1)
    await expect(ledger.locator('tfoot')).toContainText('$0')
  })

  await test.step('The end: the proof page, and the strip is gone', async () => {
    await next(page, 'Last: try to break it').click()
    await expect(page).toHaveURL(/\/proof$/)
    await expect(page.getByRole('heading', { level: 1, name: 'Try to break it.' })).toBeVisible()
    await expect(strip(page)).toHaveCount(0)
  })
})

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

  test('the tour goes on by itself when somebody only presses the yellow strip', async ({ page }) => {
    test.setTimeout(90_000)
    await start(page)
    await next(page, 'Do it for me').click()
    await next(page, 'Next: book it').click()
    await expect(page).toHaveURL(/\/booking\//)
    await next(page, 'Do it for me').click()
    await expect(page).toHaveURL(/\/office$/)
    await next(page, 'Do it for me').click()
    await expect(page).toHaveURL(/\/crew\/stops\//)

    // On a phone the switch for the signal is a part of the strip.
    const signal = strip(page).getByRole('switch', { name: 'No signal' })
    const phone = page.locator('.sync-strip')
    await signal.check()
    await page.getByRole('button', { name: 'Tick all' }).click()
    await page.getByRole('button', { name: 'Everything is loaded' }).click()
    await expect(phone).toContainText('saved on this phone')
    await signal.uncheck()
    await expect(phone).toContainText('The office has everything', { timeout: 20_000 })

    await next(page, 'Do it for me').click()
    await expect(page).toHaveURL(/\/office\/orders\/\d+#road/)
    await expect(page.locator('.photos img')).toHaveCount(1)
    await strip(page).getByRole('button', { name: 'Leave the tour' }).click()
    await expect(strip(page)).toHaveCount(0)
    await page.reload()
    await expect(strip(page)).toHaveCount(0)
  })
})
