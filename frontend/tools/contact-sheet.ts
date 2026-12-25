/**
 * Twenty-four plans on one sheet, each as a model and from above: every kind of event, 10 to 300 guests, by day and in the evening.
 *
 *   node tools/contact-sheet.ts        writes docs/reviews/plans-model.webp and docs/reviews/plans-above.webp
 */
import { mkdirSync, writeFileSync } from 'node:fs'

import type { Page } from '@playwright/test'

import { launch, settled, SITE } from './browser.ts'

const KINDS = ['garden-wedding', 'company-picnic', 'backyard-birthday', 'school-festival', 'conference-lunch', 'evening-gala']
const GUESTS = [[120, 300, 40, 200], [80, 250, 10, 160], [25, 60, 100, 15], [300, 90, 180, 50], [70, 140, 20, 240], [180, 110, 280, 36]]
const STYLES = ['Classic', 'Full', 'Simple', 'Classic']
const plans = KINDS.flatMap((kind, k) => GUESTS[k]!.map((guests, i) => ({ kind, guests, style: STYLES[(i + k) % 4]!, light: (i + k) % 2 ? 'evening' : 'day' })))

const browser = await launch()
interface Picture { title: string; model: string; above: string }

async function take({ kind, guests, style, light }: (typeof plans)[number]): Promise<Picture> {
  const context = await browser.newContext({ viewport: { width: 1360, height: 860 }, reducedMotion: 'reduce' })
  await context.addCookies([{ name: 'light', value: light, url: SITE }])
  const page = await context.newPage()
  await page.goto(`${SITE}/plan?kind=${kind}&guests=${guests}`)
  await page.locator('.work-sheet .piece').first().waitFor()
  await page.locator('.versions label', { hasText: style }).click()
  await page.waitForFunction(() => !document.querySelector('.bench-wait.is-on'))
  const total = (await page.locator('.bench-block .cell-price').innerText()).match(/\$[\d,]+/)![0]
  const above = await part(page)
  await page.getByRole('button', { name: 'Paper model' }).click()
  await page.locator('.model-box canvas').waitFor()
  await settled(page)
  const model = await part(page)
  await context.close()
  return { title: `${kind.replace('-', ' ')}, ${guests}, ${style}, ${light}, ${total}`, model, above }
}
const part = async (page: Page) => (await page.locator('.bench-view').screenshot({ type: 'jpeg', quality: 88 })).toString('base64')

const pictures: Picture[] = []
for (let i = 0; i < plans.length; i += 4) pictures.push(...(await Promise.all(plans.slice(i, i + 4).map(take))))

mkdirSync('../docs/reviews', { recursive: true })
for (const side of ['model', 'above'] as const) {
  const page = await browser.newPage({ viewport: { width: 1920, height: 400 } })
  await page.setContent(`<body style="margin:0;padding:8px;background:#fffaf0;color:#14205c;font:600 15px Arial;display:grid;grid-template-columns:repeat(4,1fr);gap:8px">${pictures
    .map((one) => `<figure style="margin:0"><img style="display:block;width:100%" src="data:image/jpeg;base64,${one[side]}"><figcaption style="padding:3px 2px">${one.title}</figcaption></figure>`).join('')}`)
  await page.evaluate(() => Promise.all([...document.images].map((image) => image.decode())))
  const png = (await page.screenshot({ fullPage: true })).toString('base64')
  const webp = await page.evaluate(async (data) => {
    const image = new Image()
    image.src = `data:image/png;base64,${data}`
    await image.decode()
    const canvas = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height })
    canvas.getContext('2d')!.drawImage(image, 0, 0)
    return canvas.toDataURL('image/webp', 0.86).split(',')[1]!
  }, png)
  writeFileSync(`../docs/reviews/plans-${side}.webp`, Buffer.from(webp, 'base64'))
  await page.close()
}
await browser.close()
console.log(`${pictures.length} plans\n${pictures.map((one) => one.title).join('\n')}`)
