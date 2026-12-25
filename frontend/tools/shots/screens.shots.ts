/** The papers and screens on the home page: the wedding of the first screen on its way through the company. All of them are what the application really shows. */

import { execFileSync } from 'node:child_process'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'

import type { Page } from '@playwright/test'

import { addDays, clock, expect, role, settled, test } from '../../e2e/fixtures'
import { type Event, build, drive, fillDetails, load, payEverything, pickUp, planTruck, sign } from '../../e2e/walk'

const RAW = '../.shots/screens'
const save = (page: Page, name: string, address: string) => page.request.get(`/api${address}`).then(async (answer) => writeFileSync(`${RAW}/${name}.pdf`, await answer.body()))

test.use({ deviceScaleFactor: 2, allowed: /ERR_INTERNET_DISCONNECTED/ })

test('one wedding on its way through the company', async ({ page, context }) => {
  rmSync(RAW, { recursive: true, force: true })
  mkdirSync(RAW, { recursive: true })
  await page.goto('/')
  await page.locator('[data-book]').click()
  await expect(page).toHaveURL(/\/booking\//)
  await fillDetails(page)
  await page.getByRole('button', { name: 'Fill in name and signature' }).click()
  await page.getByLabel('I have read the plan').check()
  await page.locator('.sign-here').screenshot({ path: `${RAW}/sign.png` })
  await sign(page)
  const event: Event = await payEverything(page)
  const id = event.page.split('/').at(-1)
  await save(page, 'contract', `/portal/events/${id}/documents/contract-1.pdf`)

  await clock(page, addDays(event.delivery, -1), 9 * 60)
  await role(page, 'office')
  await page.goto(`/office/trucks?day=${event.delivery}`)
  await page.getByRole('button', { name: new RegExp(event.title) }).first().click()
  const dialog = page.getByRole('dialog', { name: event.title })
  await expect(dialog).toContainText('Too heavy')
  await settled(page)
  await dialog.screenshot({ path: `${RAW}/truck.png` })
  await planTruck(page, event)
  const board = (await (await page.request.get(`/api/office/trucks?day=${event.delivery}`)).json()) as { trips: { id: number; day: string }[] }
  await save(page, 'load-list', `/office/trucks/trips/${board.trips.find(({ day }) => day === event.delivery)!.id}/load-list.pdf`)

  await load(page, event)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('tab', { name: 'List' }).click()
  await settled(page)
  await page.screenshot({ path: `${RAW}/phone-list.png` })
  await page.evaluate(() => navigator.serviceWorker.ready)
  await context.setOffline(true)
  await drive(page)
  await page.getByRole('tab', { name: 'Plan' }).click()
  await expect(page.locator('.sync-strip')).toContainText('saved on this phone')
  await settled(page)
  await page.screenshot({ path: `${RAW}/phone-plan.png` })
  await context.setOffline(false)
  await page.setViewportSize({ width: 1440, height: 900 })
  await build(page)
  await expect(page.locator('.sync-strip')).toContainText('The office has everything', { timeout: 20_000 })

  await pickUp(page, event, 2)
  await role(page, 'office')
  await page.goto(`${event.order}#returns`)
  await page.getByRole('button', { name: 'As the crew has counted' }).click()
  await page.getByRole('button', { name: 'Show it to the customer' }).click()
  await expect(page.getByText('The customer has seen it')).toBeVisible()
  await role(page, 'customer')
  // As wide as on a phone, where most people will read it
  await page.setViewportSize({ width: 500, height: 900 })
  await page.goto(event.page)
  await page.locator('.damage').first().screenshot({ path: `${RAW}/answer.png` })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.getByRole('button', { name: 'That is fine' }).click()
  await expect(page.getByText('We look at your answer')).toBeVisible()
  await role(page, 'office')
  await page.goto(`${event.order}#returns`)
  await page.getByRole('button', { name: 'Put it on the invoice' }).click()
  await page.getByRole('button', { name: 'Close the order, and send the final invoice' }).click()
  await expect(page.locator('.desk-head')).toContainText('Closed')
  await save(page, 'invoice', `${event.order}/documents/invoice.pdf`)
  execFileSync('../backend/.venv/Scripts/python.exe', ['../backend/scripts/save_pictures.py', RAW, 'public/pictures/screens'], { stdio: 'inherit' })
})
