/** The nine portfolio images in portfolio/, taken from the running application with its real prices:
 *  npx playwright test -c tools/shots/config.ts portfolio.shots */

import { mkdirSync, statSync } from 'node:fs'

import type { Page } from '@playwright/test'

import { expect, role, settled, test } from '../../e2e/fixtures'
import { drive, fillDetails, load, payEverything, planTruck, sign, writeSignature } from '../../e2e/walk'

const OUT = '../portfolio'
mkdirSync(OUT, { recursive: true })

test.use({ viewport: { width: 1440, height: 1080 }, deviceScaleFactor: 2, allowed: /ERR_INTERNET_DISCONNECTED/ })

async function shoot(page: Page, name: string): Promise<void> {
  await page.mouse.move(2, 2)
  await settled(page)
  const picture = await page.screenshot({ path: `${OUT}/${name}.png` })
  console.log(`${name}.png  ${picture.readUInt32BE(16)} x ${picture.readUInt32BE(20)}  ${(statSync(`${OUT}/${name}.png`).size / 1048576).toFixed(2)} MB`)
}

test.describe('the cover', () => {
  test.use({ viewport: { width: 1280, height: 960 }, deviceScaleFactor: 1.25 })
  test('01 cover', async ({ page }) => {
    await page.goto('/')
    await expect(page.locator('canvas[data-paper="still"]').first()).toBeVisible({ timeout: 30_000 })
    await shoot(page, '01-cover')
  })
})

test('02 planner', async ({ page }) => {
  await page.goto('/plan?guests=160&kind=garden-wedding')
  await expect(page.locator('.work-sheet')).toBeVisible()
  await shoot(page, '02-planner')
})

test('03 evening', async ({ page }) => {
  await page.goto('/plan?guests=180&kind=evening-gala')
  await expect(page.locator('.work-sheet')).toBeVisible()
  await page.locator('.light-switch').click()
  await page.getByRole('button', { name: 'Paper model' }).click()
  await expect(page.locator('canvas[data-paper="still"]').first()).toBeVisible({ timeout: 60_000 })
  await shoot(page, '03-evening')
})

test('04 portal', async ({ page }) => {
  await page.goto('/')
  await role(page, 'customer')
  await page.goto('/portal')
  await page.getByRole('link', { name: /Wedding of Ana and Mateo/ }).first().click()
  await expect(page.locator('.event-sheet')).toBeVisible()
  await shoot(page, '04-portal')
})

test('05 trucks', async ({ page }) => {
  await page.goto('/')
  await role(page, 'office')
  await page.goto('/office/trucks')
  await expect(page.getByRole('group', { name: /^Crease/ }).first()).toBeVisible()
  await shoot(page, '05-trucks')
})

test('07 inbox', async ({ page }) => {
  await page.goto('/')
  await role(page, 'office')
  await page.goto('/office/inbox')
  await page.locator('.inbox-list li').filter({ hasText: 'Maren Oduya' }).getByRole('link').first().click()
  await expect(page.locator('.letter-body mark').first()).toBeVisible()
  await shoot(page, '07-inbox')
})

test('08 proof', async ({ page }) => {
  await page.goto('/proof')
  await page.getByRole('button', { name: 'Run all eight' }).click()
  await expect(page.getByRole('region', { name: 'The eight attacks' })).toContainText('8 of 8 held.', { timeout: 60_000 })
  await page.getByRole('region', { name: 'Sell the last tent twice' }).evaluate((part) => scrollTo({ top: part.getBoundingClientRect().top + scrollY - 40, behavior: 'instant' }))
  await shoot(page, '08-proof')
})

test.describe('a page of the website, longer than one screen', () => {
  test.use({ viewport: { width: 1280, height: 2440 }, deviceScaleFactor: 1.6 })
  test('09 website', async ({ page }) => {
    await page.goto('/event-ideas/garden-wedding')
    await shoot(page, '09-website')
  })
})

/** Three pictures of the crew's phone on the blue sheet. Each one is a real screen of the same delivery, and nothing in it is changed. */
test('06 crew', async ({ page, context }) => {
  await page.goto('/')
  await page.locator('[data-book]').click()
  await expect(page).toHaveURL(/\/booking\//)
  await fillDetails(page)
  await writeSignature(page)
  await sign(page)
  const event = await payEverything(page)
  await planTruck(page, event)
  await load(page, event)
  await page.setViewportSize({ width: 390, height: 844 })
  const phones: Buffer[] = []
  const phone = async () => { await settled(page); phones.push(await page.screenshot()) }
  await page.getByRole('tab', { name: 'List' }).click()
  await phone()
  await page.evaluate(() => navigator.serviceWorker.ready)
  await context.setOffline(true)
  await drive(page)
  await page.getByRole('tab', { name: 'Plan' }).click()
  await phone()
  await page.getByRole('button', { name: 'It is set up' }).click()
  await page.getByRole('tab', { name: 'Photos' }).click()
  await page.getByRole('button', { name: /sample picture/ }).click()
  await expect(page.locator('.crew-photos img')).toBeVisible()
  await expect(page.locator('.sync-strip')).toContainText('saved on this phone')
  await phone()
  await context.setOffline(false)
  const sheet = await context.newPage()
  await sheet.setViewportSize({ width: 1440, height: 1080 })
  await sheet.setContent(`<style>body { margin: 0; height: 100vh; display: flex; justify-content: center; align-items: center; gap: 54px; background: #1a35b8;
    background-image: linear-gradient(#ffffff17 1px, transparent 1px), linear-gradient(90deg, #ffffff17 1px, transparent 1px); background-size: 36px 36px }
    img { width: 390px; height: 844px; border: 9px solid #14205c; border-radius: 34px }</style>${phones.map((picture) => `<img src="data:image/png;base64,${picture.toString('base64')}">`).join('')}`)
  await sheet.screenshot({ path: `${OUT}/06-crew.png` })
  console.log('06-crew.png')
})
