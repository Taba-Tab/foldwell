/** A private walk: node tools/try.ts <script name>. Removed before the end. */
import { type Page } from '@playwright/test'
import { launch, settled, SITE } from './browser.ts'

const browser = await launch()
export async function open(path: string, width = 1440, height = 900, more: object = {}): Promise<Page> {
  const context = await browser.newContext({ viewport: { width, height }, ...more })
  const page = await context.newPage()
  page.on('console', (message) => { if (message.type() !== 'log') console.log('console', message.type(), message.text()) })
  page.on('pageerror', (error) => console.log('error', error.message, error.stack?.slice(0, 400)))
  await page.goto(SITE + path)
  return page
}
const shot = (page: Page, name: string, full = false) => page.screenshot({ path: `../.shots/${name}.png`, fullPage: full })

const [what = 'planner'] = process.argv.slice(2)
if (what === 'planner') {
  const page = await open('/plan?guests=120')
  await page.waitForSelector('.workbench')
  await settled(page)
  await shot(page, 'planner-1')
  await page.locator('[data-kind="round-table"]').nth(6).click()
  await shot(page, 'planner-2')
  await page.click('text=Paper model')
  await page.waitForSelector('.model-box canvas.is-ready')
  await page.waitForFunction(() => document.querySelector<HTMLElement>('.model-box canvas')?.dataset.paper === 'still')
  await shot(page, 'planner-3')
}
if (what === 'planner2') {
  const page = await open('/plan?guests=180&kind=evening-gala')
  await page.waitForSelector('.workbench')
  await page.click('.light-switch')
  await page.click('#tab-price')
  await settled(page)
  await shot(page, 'planner-4')
  await page.click('#tab-add')
  await page.waitForSelector('.kits li')
  await shot(page, 'planner-5')
  await page.click('#tab-event')
  await shot(page, 'planner-6')
  await page.click('text=Paper model')
  await page.waitForFunction(() => document.querySelector<HTMLElement>('.model-box canvas')?.dataset.paper === 'still')
  await shot(page, 'planner-7')
}
if (what === 'phone') {
  const page = await open('/plan?guests=120', 390, 844, { deviceScaleFactor: 2, hasTouch: true, isMobile: true })
  await page.waitForSelector('.workbench')
  await settled(page)
  await shot(page, 'phone-1')
  await shot(page, 'phone-2', true)
}
if (what === 'book') {
  const [, width = '1440', height = '900', tag = 'book'] = process.argv.slice(2)
  const small = Number(width) < 600
  const page = await open('/plan?guests=120', Number(width), Number(height), small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  await page.waitForSelector('.workbench')
  await page.click('.bench-block .button')
  await page.waitForSelector('.booking')
  await settled(page)
  await shot(page, `${tag}-1`, true)
  await page.click('.form > .button')
  await shot(page, `${tag}-2`, true)
  await page.fill('[name=name]', 'Noor Haddad')
  await page.fill('[name=email]', 'noor.haddad@example.com')
  await page.fill('[name=phone]', '(619) 555-0117')
  await page.fill('[name=address]', '1840 Quail Garden Drive, Encinitas')
  await page.fill('[name=gate]', 'Garden gate, 36 inches')
  await page.click('.form > .button')
  await page.waitForSelector('.sign-here')
  await page.fill('[name=name]', 'Noor Haddad')
  await page.locator('.signature svg').scrollIntoViewIfNeeded()
  const box = (await page.locator('.signature svg').boundingBox())!
  await page.mouse.move(box.x + 60, box.y + 90)
  await page.mouse.down()
  for (let i = 0; i < 60; i++) await page.mouse.move(box.x + 60 + i * 4, box.y + 80 + Math.sin(i / 3) * 34 * (1 - i / 90))
  await page.mouse.up()
  await page.check('[name=accepted]')
  await shot(page, `${tag}-3`, true)
  await page.click('.form > .button')
  await page.waitForSelector('.pay-now')
  await shot(page, `${tag}-4`, true)
  await page.click('.pay-step .button')
  await page.waitForSelector('.pay')
  await shot(page, `${tag}-5`, true)
  await page.click('.button-wide')
  await page.waitForSelector('text=is yours')
  await settled(page)
  await shot(page, `${tag}-6`, true)
  await page.click('text=Open my event')
  await page.waitForSelector('.event-sheet')
  await settled(page)
  await shot(page, `${tag}-7`, true)
  console.log(page.url())
  await page.goto(SITE + '/portal')
  await page.waitForSelector('.event-list')
  await shot(page, `${tag}-8`, true)
  await page.goto(SITE + '/mailbox')
  await page.waitForSelector('.letters')
  await page.waitForTimeout(500)
  await shot(page, `${tag}-9`, true)
}
if (what === 'office') {
  const [, width = '1440', height = '900', tag = 'office', role = 'office'] = process.argv.slice(2)
  const small = Number(width) < 600
  const page = await open('/', Number(width), Number(height), small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  const token = await page.getAttribute('meta[name=csrf]', 'content')
  await page.request.post(`${SITE}/api/demo/role`, { data: { role }, headers: { 'X-CSRF-Token': token!, Origin: SITE } })
  await page.goto(`${SITE}/office`)
  await page.waitForSelector('.today')
  await settled(page)
  await shot(page, `${tag}-today`, true)
  for (const [name, path, wait] of [['orders', '/office/orders', '.list-table'], ['trucks', '/office/trucks', '.truck-board'], ['stock', '/office/stock', '.stock-table']] as const) {
    await page.goto(SITE + path)
    await page.waitForSelector(wait).catch(() => console.log('missing', wait))
    await settled(page)
    await shot(page, `${tag}-${name}`, small)
  }
  const wanted: [string, string[]][] = [['Nadia and Theo', ['items', 'money']], ['Quail Hollow', ['items', 'history']], ['Greta', ['returns', 'messages']], ['Ana and Mateo', ['road', 'messages']]]
  await Promise.all(wanted.map(async ([name, tabs], number) => {
    const own = await page.context().newPage()
    await own.goto(`${SITE}/office/orders?text=${encodeURIComponent(name)}`)
    await own.locator('.list-table tbody a').first().click()
    await own.waitForSelector('.dossier')
    for (const tab of tabs) {
      await own.click(`.folder .tabs a[href="#${tab}"]`)
      await settled(own)
      await shot(own, `${tag}-order-${number + 1}-${tab}`, true)
    }
  }))
}
if (what === 'inbox') {
  const [, width = '1440', height = '900', tag = 'inbox'] = process.argv.slice(2)
  const small = Number(width) < 600
  const page = await open('/', Number(width), Number(height), small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  const token = await page.getAttribute('meta[name=csrf]', 'content')
  await page.request.post(`${SITE}/api/demo/role`, { data: { role: 'office' }, headers: { 'X-CSRF-Token': token!, Origin: SITE } })
  await page.goto(`${SITE}/office/inbox`)
  await page.waitForSelector('.inbox-list')
  await settled(page)
  await shot(page, `${tag}-list`, true)
  const links = await page.locator('.inbox-list h2 a').evaluateAll((all) => all.map((a) => (a as HTMLAnchorElement).href))
  await page.goto(`${SITE}/office/inbox?tab=answered`)
  await page.waitForSelector('.inbox-list')
  await settled(page)
  await shot(page, `${tag}-answered`, true)
  const old = await page.locator('.inbox-list h2 a').evaluateAll((all) => all.map((a) => (a as HTMLAnchorElement).href))
  await page.goto(`${SITE}/office/inbox?tab=closed`)
  await page.waitForSelector('.inbox-list')
  const closed = await page.locator('.inbox-list h2 a').evaluateAll((all) => all.map((a) => (a as HTMLAnchorElement).href))
  const pages: [string, string][] = [...links.map((link, i): [string, string] => [link, `new-${i + 1}`]), [old[0]!, 'old-1'], [old[2]!, 'old-3'], [closed[0]!, 'closed-1']]
  await Promise.all(pages.map(async ([link, name]) => {
    const own = await page.context().newPage()
    own.on('console', (message) => { if (message.type() !== 'log') console.log('console', message.type(), message.text()) })
    await own.goto(link)
    await own.waitForSelector('.inquiry')
    await settled(own)
    await shot(own, `${tag}-${name}`, true)
  }))
}
if (what === 'portal') {
  const [, width = '1440', height = '900', tag = 'portal'] = process.argv.slice(2)
  const small = Number(width) < 600
  const page = await open('/', Number(width), Number(height), small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  const token = await page.getAttribute('meta[name=csrf]', 'content')
  await page.request.post(`${SITE}/api/demo/role`, { data: { role: 'customer' }, headers: { 'X-CSRF-Token': token!, Origin: SITE } })
  await page.goto(`${SITE}/portal`)
  await page.waitForSelector('main a')
  await settled(page)
  await shot(page, `${tag}-list`, true)
  const links = await page.locator('main a[href*="/portal/events/"]').evaluateAll((all) => all.map((a) => (a as HTMLAnchorElement).href))
  for (const [number, link] of [...new Set(links)].entries()) {
    await page.goto(link)
    await page.waitForSelector('.event-sheet')
    await settled(page)
    await shot(page, `${tag}-event-${number + 1}`, true)
  }
}
if (what === 'crew') {
  const [, width = '1440', height = '900', tag = 'crew', night = ''] = process.argv.slice(2)
  const small = Number(width) < 600
  const page = await open('/', Number(width), Number(height), small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  const token = await page.getAttribute('meta[name=csrf]', 'content')
  await page.request.post(`${SITE}/api/demo/role`, { data: { role: 'crew' }, headers: { 'X-CSRF-Token': token!, Origin: SITE } })
  await page.goto(`${SITE}/crew`)
  await page.waitForSelector('.crew-stop')
  if (night) await page.getByRole('button', { name: /night/i }).first().click()
  await settled(page)
  await shot(page, `${tag}-day`)
  await page.locator('.crew-stop').first().click()
  await page.waitForSelector('[role=tab], .crew-tabs')
  await settled(page)
  await shot(page, `${tag}-stop`)
  const tabs = page.locator('.crew-tabs button, [role=tab]')
  for (let i = 0; i < await tabs.count(); i++) { await tabs.nth(i).click(); await settled(page); await shot(page, `${tag}-tab-${i + 1}`) }
  await page.goto(`${SITE}/crew/wrong`)
  await settled(page)
  await shot(page, `${tag}-wrong`)
}
if (what === 'quote') {
  const [, width = '1440', height = '900', tag = 'quote'] = process.argv.slice(2)
  const small = Number(width) < 600
  const page = await open('/', Number(width), Number(height), small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  const token = await page.getAttribute('meta[name=csrf]', 'content')
  await page.request.post(`${SITE}/api/demo/role`, { data: { role: 'office' }, headers: { 'X-CSRF-Token': token!, Origin: SITE } })
  await page.goto(`${SITE}/office/inbox`)
  await page.locator('.inbox-list h2 a').first().click()
  await page.getByRole('link', { name: 'Make the quote' }).click()
  await page.waitForSelector('.quote-form')
  await settled(page)
  await shot(page, `${tag}-1`, true)
  await page.goto(`${SITE}/office/inbox`)
  await page.waitForSelector('.inbox-list')
  await page.getByRole('button', { name: 'Paste an email' }).click()
  await settled(page)
  await shot(page, `${tag}-2`)
}
if (what === 'planner3') {
  const [, width = '1440', height = '900', tag = 'p3'] = process.argv.slice(2)
  const small = Number(width) < 600
  const page = await open('/plan?guests=120', Number(width), Number(height), small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  await page.waitForSelector('.workbench')
  await settled(page)
  const box = (await page.locator('[data-kind="round-table"]').first().boundingBox())!
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  if (small) await page.locator('[data-kind="round-table"]').first().tap()
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2 - 60, { steps: 4 })
  await shot(page, `${tag}-drag`)
  await page.mouse.up()
  await page.waitForSelector('.problems')
  await shot(page, `${tag}-problem`, small)
  await page.getByRole('button', { name: 'Save and share' }).click()
  await page.waitForSelector('dialog[open]')
  await shot(page, `${tag}-share`)
  const days = await page.evaluate(async () => {
    for (let i = 2; i < 30; i++) {
      const day = new Date(Date.parse(document.querySelector<HTMLInputElement>('input[name=date]')!.value) - i * 7 * 86400000).toISOString().slice(0, 10)
      const answer = await fetch('/api/plans/draw', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': (await (await fetch('/api/session')).json()).csrf ?? '' }, body: JSON.stringify({ kind: 'garden-wedding', guests: 120, event_date: day }) })
      if (!answer.ok) return ''
      const look = await answer.json()
      if (!look.availability.free) return day
    }
    return ''
  })
  await page.goto(`${SITE}/plan?guests=120&date=${days}`)
  await page.waitForSelector('.ways')
  await settled(page)
  await shot(page, `${tag}-ways`, small)
}
if (what === 'tour') {
  const [, width = '1440', height = '900', tag = 'tour'] = process.argv.slice(2)
  const isPhone = Number(width) < 700
  const page = await open('/tour', Number(width), Number(height), isPhone ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {})
  await page.waitForSelector('[data-open-step]:not([hidden])')
  await settled(page)
  await shot(page, `${tag}-0`, true)
  await page.click('text=Start the tour')
  await page.waitForSelector('.tour')
  if (!isPhone) await page.waitForSelector('.is-ready')
  await page.waitForTimeout(2500)
  await shot(page, `${tag}-1`)
  await page.click('.tour-next')
  await page.waitForSelector('.tour.is-done')
  await page.waitForTimeout(2500)
  await shot(page, `${tag}-1b`)
  await page.click('.tour-next')
  await page.waitForURL(/booking/)
  await page.waitForSelector('.example-help')
  await page.waitForTimeout(500)
  await shot(page, `${tag}-2`)
  await page.click('text=Fill in an example')
  await page.waitForTimeout(200)
  await shot(page, `${tag}-2b`)
  await page.click('text=Go on to the contract')
  await page.click('text=Fill in name and signature')
  await page.locator('[name="accepted"]').scrollIntoViewIfNeeded()
  await page.waitForTimeout(200)
  await shot(page, `${tag}-2c`)
  await page.locator('[name="accepted"]').check()
  await page.click('text=Sign the contract')
  await page.click('button:has-text("Pay $")')
  await page.waitForURL(/test-payment/)
  await shot(page, `${tag}-2d`)
  await page.click('button:has-text("Pay $")')
  await page.waitForURL(/thank-you/)
  await page.waitForSelector('.tour.is-done')
  await page.waitForTimeout(500)
  await shot(page, `${tag}-2e`)
  await page.click('.tour-next')
  await page.waitForURL(/office/)
  await page.waitForSelector('.tasks')
  await page.waitForTimeout(500)
  await shot(page, `${tag}-3`)
  console.log(await page.locator('.tour p').textContent())
  await page.click('.tour-next')
  await page.waitForURL(/crew/)
  await page.waitForSelector('.crew-main')
  await page.waitForTimeout(700)
  await shot(page, `${tag}-4`)
  console.log(await page.locator('.tour p').textContent())
  await page.click('.tour-next')
  await page.waitForURL(/orders/)
  await page.waitForSelector('.dossier')
  await page.waitForTimeout(700)
  await shot(page, `${tag}-5`)
  console.log(await page.locator('.tour p').textContent())
}
if (what === 'proof') {
  const [width = '1440', height = '900', tag = 'proof', night = ''] = process.argv.slice(3)
  const page = await open('/proof', Number(width), Number(height))
  if (night) await page.click('.light-switch')
  await settled(page)
  await shot(page, `${tag}-0`)
  await page.click('[data-all]')
  await page.waitForFunction(() => /^8 of 8|broke/.test(document.querySelector('[data-sum]')!.textContent!) || document.querySelector('.attack-result .notice'), null, { timeout: 90000 })
  await page.waitForTimeout(700)
  console.log(await page.locator('[data-sum]').textContent())
  console.log(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth))
  await page.evaluate(() => scrollTo(0, 0))
  await shot(page, `${tag}-1`)
  for (const [i, section] of (await page.locator('[data-attack]').all()).entries()) await section.screenshot({ path: `../.shots/${tag}-a${i + 1}.png` })
  await shot(page, `${tag}-full`, true)
}
if (what === 'last') {
  const [, width = '1440', height = '900', tag = 'last'] = process.argv.slice(2)
  const small = Number(width) < 600
  const more = small ? { deviceScaleFactor: 2, hasTouch: true, isMobile: true } : {}
  const as = async (page: Page, role: string) => {
    const token = await page.getAttribute('meta[name=csrf]', 'content')
    await page.request.post(`${SITE}/api/demo/role`, { data: { role }, headers: { 'X-CSRF-Token': token!, Origin: SITE } })
  }
  const trucks = async () => {
    const page = await open('/', Number(width), Number(height), more)
    await as(page, 'office')
    const next = new Date(Date.now() + 7 * 86_400_000).toISOString().slice(0, 10)
    for (const [name, day] of [['now', ''], ['next', `?day=${next}`]] as const) {
      await page.goto(`${SITE}/office/trucks${day}`)
      await page.waitForSelector('.truck-board')
      await settled(page)
      await shot(page, `${tag}-trucks-${name}`, true)
    }
    const card = page.locator('.truck-board .stop-card, .truck-cell button').first()
    if (await card.count()) { await card.click(); await page.waitForTimeout(400); await shot(page, `${tag}-trucks-card`) }
  }
  const portal = async () => {
    const page = await open('/', Number(width), Number(height), more)
    await as(page, 'customer')
    await page.goto(`${SITE}/portal`)
    await page.waitForSelector('main a[href*="/portal/events/"]')
    const links = await page.locator('main a[href*="/portal/events/"]').evaluateAll((all) => [...new Set(all.map((a) => (a as HTMLAnchorElement).href))])
    for (const link of links) {
      await page.goto(link)
      await page.waitForSelector('.event-sheet')
      if (!(await page.locator('a[href$="/change"]').count())) continue
      await page.getByRole('button', { name: 'Cancel this event' }).click()
      await page.waitForTimeout(400)
      await shot(page, `${tag}-cancel`)
      await page.keyboard.press('Escape')
      await page.locator('a[href$="/change"]').click()
      await page.waitForSelector('.workbench')
      await settled(page)
      await shot(page, `${tag}-change`, true)
      break
    }
  }
  const signIn = async () => {
    const page = await open('/portal', Number(width), Number(height), more)
    await page.getByRole('button', { name: 'ana.solis@example.com' }).click()
    await page.getByRole('button', { name: 'Send me the link' }).click()
    await page.waitForSelector('.notice-ok')
    await shot(page, `${tag}-signin`, true)
    await page.getByRole('link', { name: 'your demo mailbox' }).click()
    await page.waitForSelector('.letters')
    await page.waitForTimeout(600)
    await shot(page, `${tag}-mailbox`, true)
    const href = await page.frameLocator('iframe').locator('a[href*="/portal/open"]').first().getAttribute('href')
    await page.goto(href!)
    await page.waitForSelector('text=Open my events')
    await shot(page, `${tag}-open`, true)
    await page.click('text=Open my events')
    await page.waitForSelector('main a[href*="/portal/events/"]')
    await settled(page)
    await shot(page, `${tag}-events`, true)
  }
  const done = await Promise.allSettled([trucks(), portal(), signIn()])
  for (const one of done) if (one.status === 'rejected') console.log(String(one.reason).slice(0, 600))
}
await browser.close()
