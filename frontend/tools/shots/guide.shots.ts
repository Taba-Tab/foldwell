/** The ten pictures of docs/owner-guide.md, taken from the running application: npx playwright test -c tools/shots/config.ts guide.shots */

import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'

import type { Page } from '@playwright/test'

import { expect, role, settled, test } from '../../e2e/fixtures'
import { build, drive, fillDetails, load, payEverything, pickUp, planTruck, sign, writeSignature } from '../../e2e/walk'

const RAW = '../.shots/guide'
mkdirSync(RAW, { recursive: true })

test.use({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 1.25 })

async function shoot(page: Page, name: string): Promise<void> {
  await page.mouse.move(2, 2)
  await settled(page)
  await page.screenshot({ path: `${RAW}/${name}.png` })
}

async function firstOrder(page: Page, filter: string): Promise<number> {
  const { orders } = (await (await page.request.get(`/api/office/orders?${filter}`)).json()) as { orders: { id: number }[] }
  return orders.at(-1)!.id
}

test('the office', async ({ page }) => {
  await page.goto('/')
  await role(page, 'office')
  await page.goto('/office')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await shoot(page, '1-today')

  await page.goto('/office/inbox')
  await page.locator('.inbox-list li').filter({ hasText: 'Maren Oduya' }).getByRole('link').first().click()
  await expect(page.locator('.letter-body mark').first()).toBeVisible()
  await shoot(page, '2-inbox')

  await page.goto('/office/trucks')
  await expect(page.getByRole('group', { name: /^Crease/ }).first()).toBeVisible()
  await shoot(page, '4-trucks')

  await page.goto(`/office/orders/${await firstOrder(page, 'state=booked&when=coming')}/change`)
  await expect(page.getByLabel('Why does the plan change?')).toBeVisible()
  await page.getByLabel('Why does the plan change?').fill('20 guests more')
  for (let i = 0; i < 2; i++) await page.locator('.bench').or(page.locator('main')).first().getByRole('button', { name: /more guests|guests more|10 more/i }).first().click()
  await expect(page.getByText('The price stays the same.')).toHaveCount(0)
  await shoot(page, '3-change')
})

test('the owner', async ({ page }) => {
  await page.goto('/')
  await role(page, 'owner')
  await page.goto(`/office/orders/${await firstOrder(page, 'state=booked&when=coming')}#money`)
  await page.getByRole('button', { name: 'Send money back' }).click()
  await expect(page.getByRole('dialog', { name: 'Send money back' })).toBeVisible()
  await shoot(page, '6-refund')

  await page.goto('/office/catalog')
  await page.getByRole('link', { name: 'Round table 60 inch' }).first().click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Round table 60 inch')
  await shoot(page, '7-item')

  await page.goto('/office/website')
  await page.getByRole('link', { name: 'Home', exact: true }).click()
  await page.getByLabel('Headline, two lines').fill('Your party,\nin feet and inches.')
  await shoot(page, '8-website')

  await page.goto('/office/settings')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Settings')
  await shoot(page, '9-settings')

  await page.goto('/office/reports')
  await expect(page.getByRole('heading', { name: 'Booked and paid' })).toBeVisible()
  await shoot(page, '10-reports')
})

test('a return with a damage', async ({ page }) => {
  await page.goto('/')
  await page.locator('[data-book]').click()
  await expect(page).toHaveURL(/\/booking\//)
  await fillDetails(page)
  await writeSignature(page)
  await sign(page)
  const event = await payEverything(page)
  await planTruck(page, event)
  await load(page, event)
  await drive(page)
  await build(page)
  await pickUp(page, event, 2)
  await role(page, 'office')
  await page.goto(`${event.order}#returns`)
  await page.getByRole('button', { name: 'As the crew has counted' }).click()
  await expect(page.getByRole('button', { name: 'Show it to the customer' })).toBeVisible()
  await shoot(page, '5-returns')
})

test.afterAll(() => {
  execFileSync('../backend/.venv/Scripts/python.exe', ['-c', `
import sys
from pathlib import Path
from PIL import Image
goal = Path('../docs/owner-guide'); goal.mkdir(parents=True, exist_ok=True)
for file in Path(sys.argv[1]).glob('*.png'):
    Image.open(file).convert('RGB').save(goal / f'{file.stem}.webp', quality=86, method=6)
`, RAW], { stdio: 'inherit' })
})
