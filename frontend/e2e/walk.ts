/** The way of one order, step by step, each done on the screen of the person who does it in the company. For the test of the whole path and for pictures. */

import type { Page } from '@playwright/test'

import { addDays, clock, drawSignature, expect, role } from './fixtures'

/** Where to find the event again: its page for the customer, its page for the office, and its two days */
export interface Event { title: string; number: string; page: string; delivery: string; pickup: string; order: string }

export const PALOMA = { name: 'Paloma Quintero', email: 'paloma.quintero@example.com', phone: '(619) 555-0117', street: '1840 Kite Tail Lane, Encinitas', title: 'Quintero garden wedding' }

/** From the first step of the booking to the page of the contract */
export async function fillDetails(page: Page, who = PALOMA): Promise<void> {
  await expect(page.getByRole('heading', { name: 'Who are we building for?' })).toBeVisible()
  await page.getByLabel('Your name').fill(who.name)
  await page.getByLabel('Email').fill(who.email)
  await page.getByLabel('Phone').fill(who.phone)
  await page.getByLabel('Street and town').fill(who.street)
  await page.getByLabel('Name of the event').fill(who.title)
  await page.getByRole('button', { name: 'Go on to the contract' }).click()
  await expect(page.getByRole('heading', { name: 'Read it once, then sign.' })).toBeVisible()
}

export async function writeSignature(page: Page, name = PALOMA.name): Promise<void> {
  await page.getByLabel('Type your full name').fill(name)
  await drawSignature(page)
  await page.getByLabel('I have read the plan').check()
}

export const sign = (page: Page) => page.getByRole('button', { name: 'Sign the contract' }).click()

/** Deposit and rest on the test page, so that everything is settled before the truck leaves */
export async function payEverything(page: Page, title = PALOMA.title): Promise<Event> {
  await page.getByRole('button', { name: /^Pay \$/ }).click()
  await payOnTestPage(page)
  await expect(page.getByRole('heading', { name: /is yours/ })).toBeVisible()
  await page.getByRole('link', { name: 'Open my event' }).click()
  await expect(page.locator('.event-sheet')).toBeVisible()
  const id = page.url().split('/').at(-1)
  const facts = (await (await page.request.get(`/api/portal/events/${id}`)).json()) as { delivery_day: string; pickup_day: string; number: number }
  const event = { title, number: `F-${facts.number}`, page: page.url(), delivery: facts.delivery_day, pickup: facts.pickup_day, order: `/office/orders/${id}` }
  await page.getByRole('button', { name: /^Pay / }).first().click()
  await payOnTestPage(page)
  await expect(page.getByRole('heading', { name: 'Everything is paid.' })).toBeVisible()
  return event
}

async function payOnTestPage(page: Page): Promise<void> {
  await expect(page.getByText('Test payment. No money moves.')).toBeVisible()
  await page.getByRole('button', { name: /^Pay \$/ }).click()
}

/** The day before the delivery: both ways get a truck and two people. */
export async function planTruck(page: Page, event: Event, truck = 'Crease', people = ['Dele Okoro', 'Marisol Vega']): Promise<void> {
  await clock(page, addDays(event.delivery, -1), 9 * 60)
  await role(page, 'office')
  await page.goto('/office')
  await expect(page.getByRole('listitem').filter({ hasText: event.title })).toHaveCount(2)
  await putOnTruck(page, event, event.delivery, truck)
  await page.goto('/office')
  await putOnTruck(page, event, event.pickup, truck)
  for (const day of [event.delivery, event.pickup]) {
    await page.goto(`/office/trucks?day=${day}`)
    await cell(page, truck, day).getByRole('button', { name: /Who drives/ }).click()
    for (const name of people) await page.getByLabel(name).check()
    await page.getByRole('button', { name: 'Save', exact: true }).click()
    await expect(cell(page, truck, day)).toContainText(people.map((name) => name.split(' ')[0]).join(', '))
  }
}

/** One truck on one day of the board */
export const cell = (page: Page, truck: string, day: string) => page.getByRole('group', { name: new RegExp(`^${truck}, .* ${Number(day.slice(8))}$`) })

/** From the line on the Today page to the truck, with the button of this line */
async function putOnTruck(page: Page, event: Event, day: string, truck: string): Promise<void> {
  await page.locator(`a[href*="/office/trucks?day=${day}"]`).first().click()
  await expect(page.getByRole('dialog', { name: event.title })).toBeVisible()
  await page.getByRole('listitem').filter({ hasText: truck }).getByRole('button', { name: 'Put it here' }).click()
  await expect(cell(page, truck, day)).toContainText(event.title)
}

/** The morning of the delivery, on the phone in the warehouse */
export async function load(page: Page, event: Event): Promise<void> {
  await clock(page, event.delivery, 7 * 60)
  await role(page, 'crew')
  await page.goto('/crew')
  await page.getByRole('link', { name: new RegExp(event.title) }).click()
  await page.getByRole('button', { name: 'Tick all' }).click()
  await page.getByRole('button', { name: 'Everything is loaded' }).click()
  await expect(page.locator('.sync-strip')).toContainText('The office has everything')
}

export async function drive(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'We are leaving' }).click()
  await page.getByRole('button', { name: 'We are there' }).click()
}

export async function build(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'It is set up' }).click()
  await page.getByRole('tab', { name: 'Photos' }).click()
  await page.getByRole('button', { name: /sample picture/ }).click()
  await expect(page.locator('.crew-photos img')).toBeVisible()
  await customerSigns(page)
}

export async function customerSigns(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Customer signs' }).click()
  await drawSignature(page)
  await page.getByRole('button', { name: 'Done, all signed' }).click()
}

/** The same crew brings everything back. `missing`: chairs that have stayed somewhere */
export async function pickUp(page: Page, event: Event, missing = 0): Promise<void> {
  await clock(page, event.pickup, 9 * 60)
  await role(page, 'crew')
  await page.goto('/crew')
  await page.locator('.crew-stop.is-pickup', { hasText: event.title }).click()
  await drive(page)
  if (!missing) await page.getByRole('button', { name: 'All back, nothing broken' }).click()
  else {
    const chairs = page.locator('.count-list li', { hasText: /chair/i }).first()
    await chairs.getByRole('button', { name: 'Not all' }).click()
    await chairs.getByRole('button', { name: 'Missing: one more' }).click({ clickCount: missing })
    await page.getByRole('button', { name: 'The rest is all right' }).click()
  }
  await page.getByRole('button', { name: 'Counted and loaded' }).click()
  await customerSigns(page)
  await expect(page.locator('.sync-strip')).toContainText('The office has everything', { timeout: 20_000 })
}
