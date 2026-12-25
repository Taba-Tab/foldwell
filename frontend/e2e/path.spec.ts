/** The way of one order through the whole company, in one browser: drawing, booking, payment, truck, crew without a signal, return, final invoice. */

import { api, expect, role, test } from './fixtures'
import { type Event, build, drive, fillDetails, load, payEverything, pickUp, planTruck, sign, writeSignature } from './walk'

test.use({ allowed: /ERR_INTERNET_DISCONNECTED/ })

test('one drawing goes through the whole company, to the final invoice', async ({ page, context }) => {
  test.setTimeout(120_000)
  let event!: Event

  await test.step('A visitor draws an event', async () => {
    await page.goto('/')
    await page.locator('.sentence input[name=guests]').fill('80')
    await page.getByRole('button', { name: 'Draw it' }).click()
    await expect(page).toHaveURL(/\/plan/)
    await expect(page.locator('.bench-block')).toContainText('80')
    await page.locator('.bench-block .button').click()
    await expect(page).toHaveURL(/\/booking\//)
  })

  await test.step('Details, contract, signature and payment', async () => {
    await fillDetails(page)
    await writeSignature(page)
    await sign(page)
    event = await payEverything(page)
  })

  await test.step('The office puts delivery and pickup on a truck, with two people', () => planTruck(page, event))

  await test.step('The crew loads with a signal and delivers without one', async () => {
    await load(page, event)
    await page.evaluate(() => navigator.serviceWorker.ready)
    await context.setOffline(true)
    await drive(page)
    // The phone restarts in the middle of the work, still without a signal.
    await page.reload()
    await build(page)
    await expect(page.locator('.sync-strip')).toContainText('5 reports are saved on this phone')
    await context.setOffline(false)
    await expect(page.locator('.sync-strip')).toContainText('The office has everything', { timeout: 20_000 })
  })

  await test.step('The office sees the delivery once, with photo and signature', async () => {
    await role(page, 'office')
    await page.goto(`/office/orders?text=${event.number}`)
    await page.getByRole('link', { name: event.title }).click()
    await expect(page).toHaveURL(new RegExp(event.order))
    await expect(page.locator('.desk-head')).toContainText('Set up')
    await page.getByRole('link', { name: 'Delivery and pickup' }).click()
    await expect(page.getByText('Signed by Paloma Quintero')).toHaveCount(1)
    await expect(page.locator('.photos img')).toHaveCount(1)
  })

  await test.step('The same crew picks everything up, but two chairs are missing', () => pickUp(page, event, 2))

  await test.step('The office shows the loss to the customer, who agrees', async () => {
    await role(page, 'office')
    await page.goto(`${event.order}#returns`)
    await page.getByRole('button', { name: 'As the crew has counted' }).click()
    await expect(page.getByRole('heading', { name: /2 × .*missing/ })).toBeVisible()
    await page.getByRole('button', { name: 'Show it to the customer' }).click()
    await expect(page.getByText('The customer has seen it')).toBeVisible()
    await role(page, 'customer')
    await page.goto(event.page)
    await page.getByRole('button', { name: 'That is fine' }).click()
    await expect(page.getByText('We look at your answer')).toBeVisible()
  })

  await test.step('The final invoice has every line, and the sums are right', async () => {
    await role(page, 'office')
    await page.goto(`${event.order}#returns`)
    await page.getByRole('button', { name: 'Put it on the invoice' }).click()
    await page.getByRole('button', { name: 'Close the order, and send the final invoice' }).click()
    await expect(page.locator('.desk-head')).toContainText('Closed')
    const { money } = (await (await api(page, event.order)).json()) as { money: { balance: string; charged: string; paid: string; entries: { kind: string; amount: string }[] } }
    const sum = money.entries.reduce((total, entry) => total + Math.round(Number(entry.amount) * 100), 0)
    expect(sum).toBe(Math.round(Number(money.balance) * 100))
    expect(money.entries.map((entry) => entry.kind)).toEqual(['charge', 'payment', 'payment', 'fee'])
    const invoice = await page.request.get(`/api${event.order}/documents/invoice.pdf`)
    expect(invoice.headers()['content-type']).toBe('application/pdf')
  })
})
