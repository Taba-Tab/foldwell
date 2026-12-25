/**
 * Every page at five widths, side by side: for looking at all of them with real demo data.
 *
 *   node tools/pages.ts [evening] [part of a name]        writes .shots/pages/<name>.png
 */
import { mkdirSync } from 'node:fs'

import type { Page } from '@playwright/test'

import { launch, settled, SITE } from './browser.ts'

const WIDTHS = [[375, 812], [768, 1024], [1024, 768], [1440, 900], [1920, 1080]] as const
const isEvening = process.argv.includes('evening')
const wanted = process.argv.slice(2).filter((word) => word !== 'evening')
const FOLDER = `../.shots/pages${isEvening ? '-evening' : ''}`
type Who = 'visitor' | 'customer' | 'office' | 'owner' | 'crew'

const browser = await launch()
const finder = await browser.newContext()
const asked = await finder.newPage()
const get = async <T>(path: string) => (await (await asked.request.get(`${SITE}/api/${path}`)).json()) as T
const be = async (page: Page, role: Who) => {
  if (role === 'visitor') return
  const { csrf } = (await (await page.request.get(`${SITE}/api/session`)).json()) as { csrf: string }
  await page.request.post(`${SITE}/api/demo/role`, { data: { role }, headers: { 'X-CSRF-Token': csrf, Origin: SITE } })
}
interface Row { id: number; code: string }
await be(asked, 'owner')
const one = async (query: string) => (await get<{ orders: Row[] }>(`office/orders?${query}`)).orders[0]!
const [coming, closed, overdue, out, quote, long] = await Promise.all(['state=booked&when=coming', 'state=closed', 'state=overdue', 'state=out', 'state=quote', 'text=Featherstonehaugh'].map(one))
const letter = (await get<{ messages: { id: number; title?: string; subject?: string }[] }>('office/inbox')).messages[0]!
const customer = (await get<{ customers: { id: number }[] }>('office/customers?text=Featherstonehaugh')).customers[0]!
const article = (await get<{ topics: { articles: { id: number }[] }[] }>('office/guide')).topics[0]!.articles[0]!
await be(asked, 'customer')
const event = (await get<{ id: number }[]>('portal/events'))[0]!
await be(asked, 'crew')
const stop = (await get<{ trips: { stops: { id: number }[] }[] }>('crew/day')).trips[0]!.stops[0]!

const PAGES: [string, Who, string][] = [
  ['home', 'visitor', '/'], ['rentals', 'visitor', '/rentals'], ['group', 'visitor', '/rentals/tents'], ['item', 'visitor', '/rentals/tents/tent-40-by-60-ft'], ['ideas', 'visitor', '/event-ideas'],
  ['idea', 'visitor', '/event-ideas/garden-wedding'], ['areas', 'visitor', '/areas'], ['area', 'visitor', '/areas/encinitas'], ['how', 'visitor', '/how-it-works'], ['prices', 'visitor', '/prices-and-terms'],
  ['questions', 'visitor', '/questions'], ['answer', 'visitor', '/questions?q=wind'], ['contact', 'visitor', '/contact'], ['privacy', 'visitor', '/privacy'], ['about', 'visitor', '/about-this-project'],
  ['tour', 'visitor', '/tour'], ['proof', 'visitor', '/proof'], ['plan', 'visitor', '/plan'], ['quote', 'visitor', `/quote/${quote!.code}`], ['missing', 'visitor', '/nothing-here'],
  ['portal', 'customer', '/portal'], ['event', 'customer', `/portal/events/${event.id}`],
  ['crew', 'crew', '/crew'], ['stop', 'crew', `/crew/stops/${stop.id}`],
  ['today', 'office', '/office'], ['inbox', 'office', '/office/inbox'], ['message', 'office', `/office/inbox/${letter.id}`], ['orders', 'office', '/office/orders'], ['order', 'office', `/office/orders/${coming!.id}`],
  ['money', 'office', `/office/orders/${overdue!.id}#money`], ['road', 'office', `/office/orders/${out!.id}#road`], ['returns', 'office', `/office/orders/${closed!.id}#returns`], ['long-name', 'office', `/office/orders/${long!.id}`],
  ['change', 'office', `/office/orders/${coming!.id}/change`], ['new-quote', 'office', '/office/quote'], ['trucks', 'office', '/office/trucks'], ['stock', 'office', '/office/stock'],
  ['catalog', 'owner', '/office/catalog'], ['catalog-item', 'owner', '/office/catalog/tent-40x60'], ['import', 'owner', '/office/catalog/import'], ['customers', 'owner', '/office/customers'], ['customer', 'owner', `/office/customers/${customer.id}`],
  ['emails', 'owner', '/office/outbox'], ['guide', 'owner', '/office/guide'], ['article', 'owner', `/office/guide/${article.id}`], ['assistant', 'owner', '/office/assistant'], ['website', 'owner', '/office/website'], ['texts', 'owner', '/office/website/home'],
  ['activity', 'owner', '/office/activity'], ['reports', 'owner', '/office/reports'], ['settings', 'owner', '/office/settings'], ['booking-terms', 'owner', '/office/settings/booking'], ['company', 'owner', '/office/settings/company'],
  ['towns', 'owner', '/office/settings/towns'], ['team', 'owner', '/office/team'], ['system', 'owner', '/office/system'],
]

async function strip([name, who, path]: (typeof PAGES)[number]): Promise<void> {
  const shots = await Promise.all(WIDTHS.map(async ([width, height]) => {
    const context = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' })
    if (isEvening) await context.addCookies([{ name: 'light', value: 'evening', url: SITE }])
    const page = await context.newPage()
    await be(page, who)
    await page.goto(SITE + path)
    await page.getByRole('heading', { level: 1 }).first().waitFor()
    await page.waitForFunction(() => !document.body.innerText.includes('One moment.'))
    await settled(page).catch(() => console.log(`${name} at ${width} does not come to rest`))
    // Pictures further down load only when somebody gets there.
    await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { scrollTo(0, y); await new Promise((done) => setTimeout(done, 25)) } scrollTo(0, 0) })
    const full = await page.evaluate(() => document.documentElement.scrollHeight)
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    if (wide > 0) console.log(`${name} is ${wide} px too wide at ${width}`)
    const picture = (await page.screenshot({ fullPage: true, clip: { x: 0, y: 0, width, height: Math.min(full, Math.round(width * 2.1)) } })).toString('base64')
    await context.close()
    return picture
  }))
  const sheet = await browser.newPage({ viewport: { width: 2200, height: 1000 } })
  await sheet.setContent(`<body style="margin:0;padding:6px;background:#888;display:flex;gap:6px;align-items:start">${shots.map((shot, i) => `<img style="width:${[300, 400, 440, 500, 520][i]}px" src="data:image/png;base64,${shot}">`).join('')}`)
  await sheet.evaluate(() => Promise.all([...document.images].map((image) => image.decode())))
  await sheet.screenshot({ path: `${FOLDER}/${name}.png`, fullPage: true })
  await sheet.close()
}

mkdirSync(FOLDER, { recursive: true })
const list = PAGES.filter(([name]) => !wanted.length || wanted.includes(name))
for (let i = 0; i < list.length; i += 3) await Promise.all(list.slice(i, i + 3).map((page) => strip(page).catch((error: Error) => console.log(`${page[0]}: ${error.message.slice(0, 200)}`))))
await browser.close()
console.log(`${list.length} pages`)
