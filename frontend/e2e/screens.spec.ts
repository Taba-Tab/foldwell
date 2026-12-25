/** Every page behind the website: planner, booking, portal, office and crew view. Readable in both modes, and never wider than the screen. */

import type { Page } from '@playwright/test'

import { accessible, addDays, expect, role, test } from './fixtures'

const WIDTHS = [360, 375, 720, 768, 1024, 1440, 1920]

interface Row { id: number; code: string; number: number; state: string; version: number }
const orders = async (page: Page, query: string) => ((await (await page.request.get(`/api/office/orders?${query}`)).json()) as { orders: Row[] }).orders
const get = async <T,>(page: Page, path: string) => (await (await page.request.get(`/api/office/${path}`)).json()) as T
const first = <T,>(rows: T[]): T => { expect(rows.length).toBeGreaterThan(0); return rows[0]! }

/** The address of a page may depend on what is in the demo company today. */
type Address = string | ((page: Page) => Promise<string>)
const order = (query: string, tab = ''): Address => async (page) => `/office/orders/${first(await orders(page, query)).id}${tab}`

const OFFICE: [string, Address][] = [
  ['today', '/office'],
  ['inbox', '/office/inbox'],
  ['a message', async (page) => `/office/inbox/${first((await get<{ messages: { id: number }[] }>(page, 'inbox')).messages).id}`],
  ['orders', '/office/orders'],
  ['a search without a result', '/office/orders?text=nobody-with-this-name'],
  ['a booked order', order('state=booked&when=coming')],
  ['money of an order', order('state=overdue', '#money')],
  ['the road of an order', order('state=out', '#road')],
  ['returns of a closed order', order('state=closed', '#returns')],
  ['messages of an order', order('state=booked&when=coming', '#messages')],
  ['history of an order', order('state=closed', '#history')],
  ['a very long name', order('text=Featherstonehaugh')],
  ['changing an order', async (page) => `/office/orders/${first(await orders(page, 'state=booked&when=coming')).id}/change`],
  ['a new quote', '/office/quote'],
  ['trucks', '/office/trucks'],
  ['a stop on the truck board', async (page) => {
    const board = await get<{ days: string[]; trips: { stops: { id: number; day: string }[] }[]; waiting: { id: number; day: string }[] }>(page, 'trucks')
    const stop = first([...board.waiting, ...board.trips.flatMap((trip) => trip.stops)])
    return `/office/trucks?day=${stop.day}&stop=${stop.id}`
  }],
  ['a week without a stop', async (page) => `/office/trucks?day=${addDays((await get<{ today: string }>(page, 'trucks')).today, 500)}`],
  ['stock', '/office/stock'],
  ['catalog', '/office/catalog'],
  ['an item', '/office/catalog/tent-40x60'],
  ['customers', '/office/customers'],
  ['a customer', async (page) => `/office/customers/${first((await get<{ customers: { id: number }[] }>(page, 'customers?text=Featherstonehaugh')).customers).id}`],
  ['emails', '/office/outbox'],
  ['guide', '/office/guide'],
  ['an unknown page of the office', '/office/nothing-here'],
]
const OWNER: [string, Address][] = [
  ['new item', '/office/catalog/new'], ['import', '/office/catalog/import'], ['new article', '/office/guide/new'],
  ['an article', async (page) => `/office/guide/${first((await get<{ topics: { articles: { id: number }[] }[] }>(page, 'guide')).topics).articles[0]!.id}`],
  ['assistant', '/office/assistant'], ['website', '/office/website'], ['texts of the home page', '/office/website/home'], ['activity', '/office/activity'], ['reports', '/office/reports'],
  ['prices', '/office/settings'], ['booking terms', '/office/settings/booking'], ['drawing rules', '/office/settings/drawing'], ['business', '/office/settings/company'],
  ['towns', '/office/settings/towns'], ['truck settings', '/office/settings/trucks'], ['team', '/office/team'], ['system', '/office/system'],
]
const PUBLIC: [string, Address][] = [
  ['planner', '/plan'],
  ['a quote', async (page) => page.request.post('/api/demo/role', { data: { role: 'office' } }).then(async () => `/quote/${first(await orders(page, 'state=quote')).code}`)],
  ['a booking of somebody else', async (page) => page.request.post('/api/demo/role', { data: { role: 'office' } }).then(async () => `/booking/${first(await orders(page, 'state=booked&when=coming')).code}`)],
  ['an unknown booking', '/booking/nothing-here'], ['sign in to the portal', '/portal'], ['a link that is over', '/portal/open#not-a-real-link'], ['sign in to the office', '/office'],
  ['sign in to the crew view', '/crew'], ['mailbox', '/mailbox'], ['an unknown page', '/no-such-page'],
]

/** What is wider than the screen, by name, so that the mistake is easy to find */
const tooWide = (page: Page) => page.evaluate(() => {
  const over = document.documentElement.scrollWidth - innerWidth
  if (over <= 0) return ''
  const guilty = [...document.querySelectorAll('body *')].filter((part) => part.getBoundingClientRect().right > innerWidth + 1 && !part.closest('svg, canvas')).at(-1)
  return `${innerWidth} px: ${over} px too wide, ${guilty?.tagName}.${guilty?.className}`
})

async function check(page: Page, name: string, address: Address, baseURL: string): Promise<void> {
  const path = typeof address === 'string' ? address : await address(page)
  await open(page, path)
  await accessible(page, `${name} by day`)
  const wrong = []
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: width < 768 ? 740 : 900 })
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
    wrong.push(await tooWide(page))
  }
  expect(wrong.filter(Boolean), name).toEqual([])
  await page.context().addCookies([{ name: 'light', value: 'evening', url: baseURL }])
  await page.setViewportSize({ width: 375, height: 740 })
  await page.goto('about:blank')
  await open(page, path)
  await accessible(page, `${name} on a phone in the evening`)
}

async function open(page: Page, path: string): Promise<void> {
  await page.goto(path)
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
  await expect(page.getByText('One moment.')).toHaveCount(0)
}

test.describe('screens', () => {
  test.use({ allowed: /404|410|Blocked script execution/ })
  for (const [who, pages] of [['visitor', PUBLIC], ['office', OFFICE], ['owner', OWNER]] as const) {
    for (const [name, address] of pages) {
      test(`${who}: ${name}`, async ({ page, baseURL }) => {
        if (who !== 'visitor') await role(page, who)
        await check(page, name, address, baseURL!)
      })
    }
  }

  test('customer: events and one event', async ({ page, baseURL }) => {
    await role(page, 'customer')
    await check(page, 'events', '/portal', baseURL!)
    const events = (await (await page.request.get('/api/portal/events')).json()) as { id: number }[]
    await check(page, 'one event', `/portal/events/${first(events).id}`, baseURL!)
  })

  test('crew: the day, a stop with all its lists, and large buttons', async ({ page, baseURL }) => {
    await role(page, 'crew')
    await check(page, 'the day of the crew', '/crew', baseURL!)
    const { trips } = (await (await page.request.get('/api/crew/day')).json()) as { trips: { stops: { id: number }[] }[] }
    await check(page, 'a stop', `/crew/stops/${first(trips.flatMap((trip) => trip.stops)).id}`, baseURL!)
    await page.setViewportSize({ width: 360, height: 740 })
    for (const tab of await page.getByRole('tab').all()) {
      await tab.click()
      expect(await tooWide(page)).toBe('')
      const small = await page.locator('main').evaluate((main) => [...main.querySelectorAll<HTMLElement>('button, a, input, select, [role=tab]')]
        .filter((part) => part.offsetParent && !part.closest('.hidden'))
        .map((part) => ({ part, box: (part.closest('label') ?? part).getBoundingClientRect() }))
        .filter(({ box }) => box.height < 47.5)
        .map(({ part, box }) => `${part.tagName} "${part.textContent?.trim().slice(0, 30)}" ${Math.round(box.width)}x${Math.round(box.height)}`))
      expect(small, 'smaller than a glove').toEqual([])
    }
  })
})
