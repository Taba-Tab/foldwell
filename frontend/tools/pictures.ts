/**
 * Makes the pictures of the website from the paper model: node tools/pictures.ts [first ...]
 * The server has to run. A Python script then saves them as AVIF and WebP in public/pictures.
 */
import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

import type { Page } from '@playwright/test'

import { launch, settled, SITE } from './browser.ts'
import { PORTRAIT, type Scene, SCENES } from './scenes.ts'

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

interface Bench { options: object; scenery: object; crowd: { roof: number }; lens: { view: object }; resize: () => void; setMode: (mode: string) => void; show: (pieces: object[], more: object) => void; finish: () => void }

/** The stage of the first screen, taken out of the page and made as large as the window. */
async function bench(width: number, height: number, ratio: number): Promise<Page> {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: ratio, reducedMotion: 'reduce', bypassCSP: true })
  const page = await context.newPage()
  await page.goto(`${SITE}/?lab`)
  // On small windows the model waits for a touch.
  await page.locator('[data-stage]').dispatchEvent('pointerdown')
  await page.waitForSelector('.is-ready')
  await page.locator('[data-stage]').evaluate((box) => { box.style.cssText = 'position:fixed;inset:0;z-index:99' })
  await settled(page)
  return page
}

interface Shot { pieces: { x: number }[]; mode: string; scene?: Partial<Scene>; scenery?: object; edge?: number; sides?: number; box?: [x: number, y: number, w: number, h: number]; ground?: string; yard?: object | null; texts?: [x: number, y: number, w: number, h: number][] }

/** Shows pieces on the stage and returns the finished picture. */
const picture = (page: Page, shot: Shot) => page.evaluate((shot) => {
  const { stage } = window as unknown as { stage: Bench }
  const { scene = {}, pieces } = shot
  const box = shot.box ?? scene.box ?? [0.06, 0.07, 0.88, 0.86]
  const complete = pieces.map((piece) => ({ turn: 0, size: '', seats: 0, open: 0, chair: '', cloth: '', cols: 0, rows: 0, walls: 0, lanterns: 0, uplights: 0, ...piece }))
  Object.assign(stage.options, { edge: shot.edge ?? 0, sides: shot.sides ?? 0, room: (w: number, h: number) => ({
    box: { x: w * box[0], y: h * box[1], w: w * box[2], h: h * box[3] },
    // A tree that would be cut by the edge of the picture is left out.
    keepOut: [
      { x: -9e3, y: -9e3, w: 2e4, h: 9e3 + 4 }, { x: -9e3, y: 0, w: 9e3 + 4, h }, { x: w - 4, y: 0, w: 9e3, h },
      ...(shot.texts ?? []).map(([left, top, wide, high]) => ({ x: w * left, y: h * top, w: w * wide, h: h * high })),
    ],
  }) })
  Object.assign(stage.scenery, { trees: false, truck: false, wood: undefined, people: scene.people ?? false }, shot.scenery)
  stage.crowd.roof = scene.roof ?? 1
  stage.lens.view = { turn: scene.turn ?? -24, tilt: scene.tilt ?? 33.5, zoom: 1, panX: 0, panY: 0 }
  Object.assign(stage, { width: 0 })
  stage.show([], { instantly: true })
  stage.resize()
  stage.setMode(shot.mode)
  const { fine = 1, square = 5, also = [], tall = {}, blocks = [], lamps } = scene
  const xs = pieces.map(({ x }) => x)
  const middle = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0
  const close = scene.blocks && {
    also, tall, blocks, fine, square,
    measures: scene.measures?.map(([x1, z1, x2, z2, text]) => ({ from: [x1, z1], to: [x2, z2], text, at: x1 === x2 ? [x1 - 1.9 * fine, (z1 + z2) / 2] : [(x1 + x2) / 2, z1 + (x2 - x1 < 9 * fine ? 2.7 : 1.9) * fine] })),
    // Tents and light frames have their own light. Everything else gets a friendly lamp at the front.
    lamps: lamps ?? (square === 5 ? [] : [{ x: middle, y: 9, z: 4, power: 0.7 }]),
  }
  stage.show(complete, { instantly: true, close, yard: shot.yard, ground: shot.ground ?? 'grass' })
  stage.finish()
  return document.querySelector<HTMLCanvasElement>('[data-stage] canvas')!.toDataURL('image/png')
}, shot)

const MODES = ['day', 'evening']

/** Every rental item, by day and in the evening, and in the shape that shared links use */
async function items(): Promise<void> {
  const [page, small] = await Promise.all([bench(960, 720, 1.25), bench(1200, 630, 1)])
  const only = wanted.filter((name) => name in SCENES)
  for (const [code, scene] of Object.entries(SCENES)) {
    if (only.length && !only.includes(code)) continue
    for (const mode of MODES) save(`items/${mode}-${code}`, await picture(page, { pieces: scene.pieces, mode, scene }))
    save(`share/items/${code}`, await picture(small, { pieces: scene.pieces, mode: 'day', scene }))
  }
  await Promise.all([page.context().close(), small.context().close()])
}

/** One of everything, for the page of all rentals */
async function portrait(): Promise<void> {
  const page = await bench(1440, 560, 4 / 3)
  for (const mode of MODES) save(`wide/${mode}-portrait`, await picture(page, { pieces: PORTRAIT.pieces, mode, scene: PORTRAIT, edge: 40, sides: 60, box: [0.03, 0.06, 0.94, 0.9] }))
  await page.context().close()
}

/** How each event stands in its picture. The trees are the ones of the place: 1 cypress, 2 round tree, 3 palm. */
const VIEWS: Record<string, { turn?: number; tilt?: number; roof?: number; wood?: number[]; truck?: boolean; box?: Shot['box'] }> = {
  'ideas/wedding': { turn: -28, tilt: 29, roof: 0.5 },
  'ideas/picnic': { turn: -20, tilt: 32, roof: 0.52, wood: [2, 2, 1, 2, 2, 1] },
  'ideas/birthday': { turn: -30, tilt: 28, roof: 0.55, wood: [2, 1, 2], truck: false, box: [0.08, 0.16, 0.84, 0.76] },
  'ideas/festival': { turn: 28, tilt: 33, roof: 0.4, wood: [2, 1, 2] },
  'ideas/lunch': { turn: 26, tilt: 29, roof: 0.55, wood: [2, 1, 3], truck: false },
  'ideas/gala': { turn: -22, tilt: 32, roof: 0.62, wood: [3, 1, 3], truck: false, box: [0.06, 0.12, 0.88, 0.8] },
  'areas/la-jolla': { turn: -36, tilt: 29, roof: 1, wood: [3, 2, 2, 3, 2, 3], truck: false, box: [0.12, 0.31, 0.76, 0.64] },
  'areas/encinitas': { turn: -30, tilt: 28, roof: 1, wood: [3, 3, 1, 3, 3, 3], box: [0.07, 0.24, 0.86, 0.7] },
  'areas/carlsbad': { turn: 24, tilt: 30, roof: 1, wood: [3, 3, 3] },
  'areas/escondido': { turn: -18, tilt: 26, roof: 1, wood: [2, 2, 2] },
  'areas/ramona': { turn: 18, tilt: 32, roof: 0.7, wood: [2, 1, 2] },
  'areas/julian': { turn: -26, tilt: 24, roof: 1, wood: [1, 1, 1] },
  'areas/coronado': { turn: 20, tilt: 27, roof: 1, wood: [3, 3, 1] },
  'areas/chula-vista': { turn: -40, tilt: 35, roof: 1, wood: [2, 3, 2], truck: false, box: [0.12, 0.24, 0.76, 0.7] },
}

interface Plan { pieces: { x: number }[]; yard: object | null; ground: string }

/** The same plans that the pages of ideas and towns show, drawn by the server */
const plansOfPages = () =>
  JSON.parse(execFileSync('.venv/Scripts/python.exe', ['-m', 'scripts.export_scenes'], { cwd: '../backend', encoding: 'utf8', maxBuffer: 1e8 })) as Record<string, Plan>

/** The garden wedding while the crew builds it and while the guests dance. The words of the page stand in the upper left corner. */
async function life(): Promise<void> {
  const plan = plansOfPages()['ideas/wedding']!
  const [wide, phone] = await Promise.all([bench(1440, 645, 4 / 3), bench(780, 540, 1.25)])
  const moments = {
    'day-building': { mode: 'day', scene: { turn: -20, tilt: 26, roof: 0.5 }, scenery: { trees: true, wood: [2, 1, 2], truck: true, people: 'crew' } },
    'evening-party': { mode: 'evening', scene: { turn: -26, tilt: 29, roof: 1, people: true }, scenery: { trees: true, wood: [2, 1, 2], truck: false } },
  }
  for (const [name, moment] of Object.entries(moments)) {
    save(`life/${name}`, await picture(wide, { ...plan, ...moment, edge: 30, sides: 30, box: [0.29, 0.03, 0.69, 0.94], texts: [[0, 0, 0.6, 0.35]] }))
    save(`phone/${name}`, await picture(phone, { ...plan, ...moment, edge: 30, sides: 0, box: [0.03, 0.05, 0.94, 0.9] }))
  }
  await Promise.all([wide.context().close(), phone.context().close()])
}

/** The events of the ideas and of the towns */
async function events(): Promise<void> {
  const plans = plansOfPages()
  const [page, small] = await Promise.all([bench(1280, 720, 1.5), bench(1200, 630, 1)])
  const only = wanted.filter((name) => name in VIEWS)
  for (const [name, plan] of Object.entries(plans)) {
    if (only.length && !only.includes(name)) continue
    const { turn, tilt, roof, wood, truck = true, box = [0.05, 0.1, 0.9, 0.82] } = VIEWS[name]!
    const shot = { ...plan, scene: { turn, tilt, roof, people: true }, scenery: { trees: true, wood, truck }, box }
    for (const mode of MODES) save(name.replace('/', `/${mode}-`), await picture(page, { ...shot, mode, edge: 40, sides: 60 }))
    save(`share/${name}`, await picture(small, { ...shot, mode: 'day' }))
  }
  await Promise.all([page.context().close(), small.context().close()])
}

rmSync(RAW, { recursive: true, force: true })
if (makes('items')) await items()
if (makes('portrait')) await portrait()
if (makes('events')) await events()
if (makes('life')) await life()
if (makes('first')) await first()
if (makes('icons')) await icons()
if (makes('share')) await share()
await browser.close()
if (!process.env.LOOK) execFileSync('../backend/.venv/Scripts/python.exe', ['../backend/scripts/save_pictures.py', RAW, 'public/pictures'], { stdio: 'inherit' })
