/** The way of one order through the whole company, in one browser: drawing, booking, payment, truck, crew without a signal, return, final invoice. */

import type { Page } from '@playwright/test'

import { addDays, api, clock, drawSignature, expect, role, test } from './fixtures'

test.use({ allowed: /ERR_INTERNET_DISCONNECTED/ })

test('one drawing goes through the whole company, to the final invoice', async ({ page, context }) => {
  test.setTimeout(120_000)
  let day = ''
  let number = ''
  let event = ''
  let pickup = ''
  let order = ''

  await test.step('A visitor draws an event', async () => {
    await page.goto('/')
    await page.locator('.sentence input[name=guests]').fill('80')
    await page.getByRole('button', { name: 'Draw it' }).click()
    await expect(page).toHaveURL(/\/plan/)
    await expect(page.locator('.bench-block')).toContainText('80')
    await page.locator('.bench-block .button').click()
    await expect(page).toHaveURL(/\/booking\//)
  })

  await test.step('Details, contract and signature', async () => {
    await expect(page.getByRole('heading', { name: 'Who are we building for?' })).toBeVisible()
    await page.getByLabel('Your name').fill('Paloma Quintero')
    await page.getByLabel('Email').fill('paloma.quintero@example.com')
    await page.getByLabel('Phone').fill('(619) 555-0117')
    await page.getByLabel('Street and town').fill('1840 Quail Garden Drive, Encinitas')
    await page.getByLabel('Name of the event').fill('Quintero garden wedding')
    await page.getByRole('button', { name: 'Go on to the contract' }).click()
    await expect(page.getByRole('heading', { name: 'Read it once, then sign.' })).toBeVisible()
    await page.getByLabel('Type your full name').fill('Paloma Quintero')
    await drawSignature(page)
    await page.getByLabel('I have read the plan').check()
    await page.getByRole('button', { name: 'Sign the contract' }).click()
  })

  await test.step('The deposit, paid on the test page', async () => {
    await page.getByRole('button', { name: /^Pay \$/ }).click()
    await expect(page.getByText('Test payment. No money moves.')).toBeVisible()
    await page.getByRole('button', { name: /^Pay \$/ }).click()
    await expect(page.getByRole('heading', { name: /is yours/ })).toBeVisible()
    await page.getByRole('link', { name: 'Open my event' }).click()
    await expect(page.locator('.event-sheet')).toBeVisible()
    event = page.url()
    const facts = (await (await page.request.get(`/api/portal/events/${event.split('/').at(-1)}`)).json()) as { delivery_day: string; pickup_day: string; number: number }
    day = facts.delivery_day
    pickup = facts.pickup_day
    number = `F-${facts.number}`
    // The rest is paid at once, so that everything is settled before the truck leaves.
    await page.getByRole('button', { name: /^Pay / }).first().click()
    await expect(page.getByText('Test payment. No money moves.')).toBeVisible()
    await page.getByRole('button', { name: /^Pay \$/ }).click()
    await expect(page.getByRole('heading', { name: 'Everything is paid.' })).toBeVisible()
  })

  await test.step('The office puts delivery and pickup on a truck, with two people', async () => {
    await clock(page, addDays(day, -1), 9 * 60)
    await role(page, 'office')
    await page.goto('/office')
    await expect(page.getByRole('listitem').filter({ hasText: 'Quintero' })).toHaveCount(2)
    await putOnTruck(page, day, 'Crease')
    await page.goto('/office')
    await putOnTruck(page, pickup, 'Crease')
    for (const date of [day, pickup]) {
      await page.goto(`/office/trucks?day=${date}`)
      await page.getByRole('group', { name: cell('Crease', date) }).getByRole('button', { name: /Who drives/ }).click()
      await page.getByLabel('Dele Okoro').check()
      await page.getByLabel('Marisol Vega').check()
      await page.getByRole('button', { name: 'Save', exact: true }).click()
      await expect(page.getByRole('group', { name: cell('Crease', date) })).toContainText('Dele, Marisol')
    }
  })

  await test.step('The crew loads with a signal and delivers without one', async () => {
    await clock(page, day, 7 * 60)
    await role(page, 'crew')
    await page.goto('/crew')
    await page.getByRole('link', { name: /Quintero garden wedding/ }).click()
    await page.getByRole('button', { name: 'Tick all' }).click()
    await page.getByRole('button', { name: 'Everything is loaded' }).click()
    await expect(page.locator('.sync-strip')).toContainText('The office has everything')
    await page.evaluate(() => navigator.serviceWorker.ready)
    await context.setOffline(true)
    await page.getByRole('button', { name: 'We are leaving' }).click()
    await page.getByRole('button', { name: 'We are there' }).click()
    // The phone restarts in the middle of the work, still without a signal.
    await page.reload()
    await page.getByRole('button', { name: 'It is set up' }).click()
    await page.getByRole('tab', { name: 'Photos' }).click()
    await page.getByRole('button', { name: /sample picture/ }).click()
    await expect(page.locator('.crew-photos img')).toBeVisible()
    await page.getByRole('button', { name: 'Customer signs' }).click()
    await drawSignature(page)
    await page.getByRole('button', { name: 'Done, all signed' }).click()
    await expect(page.locator('.sync-strip')).toContainText('5 reports are saved on this phone')
    await context.setOffline(false)
    await expect(page.locator('.sync-strip')).toContainText('The office has everything', { timeout: 20_000 })
  })

  await test.step('The office sees the delivery once, with photo and signature', async () => {
    await role(page, 'office')
    await page.goto(`/office/orders?text=${number}`)
    await page.getByRole('link', { name: 'Quintero garden wedding' }).click()
    order = page.url()
    await expect(page.locator('.desk-head')).toContainText('Set up')
    await page.getByRole('link', { name: 'Delivery and pickup' }).click()
    await expect(page.getByText('Signed by Paloma Quintero')).toHaveCount(1)
    await expect(page.locator('.photos img')).toHaveCount(1)
  })

  await test.step('The same crew picks everything up, but two chairs are missing', async () => {
    await clock(page, pickup, 9 * 60)
    await role(page, 'crew')
    await page.goto('/crew')
    await page.locator('.crew-stop.is-pickup', { hasText: 'Quintero garden wedding' }).click()
    await page.getByRole('button', { name: 'We are leaving' }).click()
    await page.getByRole('button', { name: 'We are there' }).click()
    const chairs = page.locator('.count-list li', { hasText: /chair/i }).first()
    await chairs.getByRole('button', { name: 'Not all' }).click()
    await chairs.getByRole('button', { name: 'Missing: one more' }).click({ clickCount: 2 })
    await page.getByRole('button', { name: 'The rest is all right' }).click()
    await page.getByRole('button', { name: 'Counted and loaded' }).click()
    await page.getByRole('button', { name: 'Customer signs' }).click()
    await expect(page.locator('.sign-text')).toContainText('2 missing')
    await drawSignature(page)
    await page.getByRole('button', { name: 'Done, all signed' }).click()
    await expect(page.locator('.sync-strip')).toContainText('The office has everything', { timeout: 20_000 })
  })

  await test.step('The office shows the loss to the customer, who agrees', async () => {
    await role(page, 'office')
    await page.goto(`${order}#returns`)
    await page.getByRole('button', { name: 'As the crew has counted' }).click()
    await expect(page.getByRole('heading', { name: /2 × .*missing/ })).toBeVisible()
    await page.getByRole('button', { name: 'Show it to the customer' }).click()
    await expect(page.getByText('The customer has seen it')).toBeVisible()
    await role(page, 'customer')
    await page.goto(event)
    await page.getByRole('button', { name: 'That is fine' }).click()
    await expect(page.getByText('We look at your answer')).toBeVisible()
  })

  await test.step('The final invoice has every line, and the sums are right', async () => {
    await role(page, 'office')
    await page.goto(`${order}#returns`)
    await page.getByRole('button', { name: 'Put it on the invoice' }).click()
    await page.getByRole('button', { name: 'Close the order, and send the final invoice' }).click()
    await expect(page.locator('.desk-head')).toContainText('Closed')
    const { money } = (await (await api(page, `/office/orders/${order.split('/').at(-1)}`)).json()) as { money: { balance: string; charged: string; paid: string; entries: { kind: string; amount: string }[] } }
    const sum = money.entries.reduce((total, entry) => total + Math.round(Number(entry.amount) * 100), 0)
    expect(sum).toBe(Math.round(Number(money.balance) * 100))
    expect(money.entries.map((entry) => entry.kind)).toEqual(['charge', 'payment', 'payment', 'fee'])
    const invoice = await page.request.get(`${order.replace('/office/', '/api/office/')}/documents/invoice.pdf`)
    expect(invoice.headers()['content-type']).toBe('application/pdf')
  })
})

const cell = (truck: string, day: string) => new RegExp(`^${truck}, .* ${Number(day.slice(8))}$`)

/** From the line on the Today page to the truck, with the button of this line. */
async function putOnTruck(page: Page, day: string, truck: string): Promise<void> {
  await page.locator(`a[href*="/office/trucks?day=${day}"]`).first().click()
  await expect(page.getByRole('dialog', { name: 'Quintero garden wedding' })).toBeVisible()
  await page.getByRole('listitem').filter({ hasText: truck }).getByRole('button', { name: 'Put it here' }).click()
  await expect(page.getByRole('group', { name: cell(truck, day) })).toContainText('Quintero garden wedding')
}
