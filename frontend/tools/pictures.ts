/**
 * Makes the pictures of the website from the paper model: node tools/pictures.ts [first ...]
 * The server has to run. A Python script then saves them as AVIF and WebP in public/pictures.
 */
import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

import { launch, settled, SITE } from './browser.ts'

const RAW = '../.shots/pictures'
const wanted = process.argv.slice(2)
const makes = (name: string) => !wanted.length || wanted.includes(name)
const browser = await launch()

function save(name: string, data: string): void {
  const file = join(RAW, `${name}.png`)
  mkdirSync(join(file, '..'), { recursive: true })
  writeFileSync(file, Buffer.from(data.split(',')[1]!, 'base64'))
}

/** The canvas of the first screen, in the shapes that home.html asks for. Once with the usual plan, and once with the one that starts the tour. */
async function first(): Promise<void> {
  const shapes = [
    { name: 'narrow', width: 390, height: 844, ratio: 2.5 },
    { name: 'panorama', width: 1760, height: 880, ratio: 1 },
    { name: 'wide', width: 1760, height: 990, ratio: 1 },
    { name: 'laptop', width: 1440, height: 900, ratio: 1 },
    { name: 'square', width: 1600, height: 1200, ratio: 1 },
  ]
  await Promise.all(['first/day', 'first/evening', 'tour/day', 'tour/evening'].map(async (set) => {
    for (const { name, width, height, ratio } of shapes) {
      const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: ratio, reducedMotion: 'reduce' })
      await context.addCookies([{ name: 'light', value: set.split('/')[1]!, url: SITE }])
      const page = await context.newPage()
      if (set.startsWith('tour')) {
        await page.goto(`${SITE}/tour`)
        await page.evaluate(() => fetch('/api/demo/tour', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"step":1}' }))
      }
      await page.goto(`${SITE}/?lab`)
      if (name === 'narrow') await page.locator('[data-stage]').dispatchEvent('pointerdown')
      await page.waitForSelector('.is-ready')
      await settled(page)
      save(`${set}-${name}`, await page.evaluate(() => {
        const { stage } = window as unknown as { stage: { finish: () => void } }
        stage.finish()
        return document.querySelector<HTMLCanvasElement>('[data-stage] canvas')!.toDataURL('image/png')
      }))
      await context.close()
    }
  }))
}

/** The drawn sign in the sizes that phones ask for, and with more blue around it for round icons. */
async function icons(): Promise<void> {
  const sign = readFileSync('public/icons/icon.svg', 'utf8')
  for (const [name, size, share] of [['icon-180', 180, 1], ['icon-192', 192, 1], ['icon-512', 512, 1], ['icon-round-512', 512, 0.74]] as const) {
    const page = await browser.newPage({ viewport: { width: size, height: size } })
    await page.setContent(`<body style="margin:0;background:#1a35b8;display:grid;place-items:center;height:100vh"><div style="width:${share * 100}%;display:grid">${sign}</div>`)
    await page.screenshot({ path: `public/icons/${name}.png` })
    await page.close()
  }
}

/** The picture that other pages show beside a link: the first screen without the bars. */
async function share(): Promise<void> {
  const page = await browser.newPage({ viewport: { width: 1600, height: 936 }, reducedMotion: 'reduce' })
  await page.goto(SITE)
  await page.waitForSelector('.is-ready')
  await settled(page)
  mkdirSync(RAW, { recursive: true })
  await page.screenshot({ path: join(RAW, 'share.png'), clip: { x: 0, y: 96, width: 1600, height: 840 } })
  await page.close()
}

rmSync(RAW, { recursive: true, force: true })
if (makes('first')) await first()
if (makes('icons')) await icons()
if (makes('share')) await share()
await browser.close()
execFileSync('../backend/.venv/Scripts/python.exe', ['../backend/scripts/save_pictures.py', RAW, 'public/pictures'], { stdio: 'inherit' })
