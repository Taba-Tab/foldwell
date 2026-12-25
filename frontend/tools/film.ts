/**
 * Joins the frames of tools/shots/film.shots.ts to one film. Chrome writes the video itself, so nothing else has to be installed.
 *
 *   node tools/film.ts          portfolio/film/foldwell.mp4
 */
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { launch } from './browser.ts'

/** `x` and `y`: the place of the pointer, both as a part of the width of the picture */
interface Note { file: string; text: string; x: number; y: number; down: boolean; melt: boolean }

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const FRAMES = join(ROOT, '.frames')

const shots = readdirSync(FRAMES).filter((name) => existsSync(join(FRAMES, name, 'notes.json'))).sort()
  .map((name) => (JSON.parse(readFileSync(join(FRAMES, name, 'notes.json'), 'utf8')) as Note[]).map((note) => ({ ...note, file: `${name}/${note.file}` })))

const browser = await launch()
const page = await browser.newPage()
page.on('console', (message) => console.log(message.text()))
page.on('pageerror', (error) => console.log(error.message))
// Video encoders exist only on secure pages, and an address on this computer counts as one. Nothing has to listen there.
await page.route(/^http:\/\/localhost:9\//, (route) => {
  const path = decodeURIComponent(new URL(route.request().url()).pathname)
  if (path === '/') return route.fulfill({ contentType: 'text/html', body: '<!doctype html><title>Film</title>' })
  const file = path.startsWith('/frames/') ? join(FRAMES, path.slice(8)) : join(ROOT, 'frontend', 'node_modules', path)
  if (!existsSync(file)) return route.fulfill({ status: 404 })
  return route.fulfill({ body: readFileSync(file), contentType: file.endsWith('js') ? 'text/javascript' : file.endsWith('jpg') ? 'image/jpeg' : 'font/woff2' })
})
await page.goto('http://localhost:9/')

const film = await page.evaluate(async (all) => {
  const [FPS, WIDTH, HEIGHT, PICTURE] = [60, 1920, 1080, 984]
  const library = '/mediabunny/dist/bundles/mediabunny.min.mjs'
  const { Output, Mp4OutputFormat, BufferTarget, CanvasSource } = (await import(library)) as typeof import('mediabunny')
  const fonts = [
    ['Bricolage', '/@fontsource-variable/bricolage-grotesque/files/bricolage-grotesque-latin-standard-normal.woff2'],
    ['Hanken', '/@fontsource-variable/hanken-grotesk/files/hanken-grotesk-latin-wght-normal.woff2'],
  ] as const
  for (const [family, file] of fonts) document.fonts.add(await new FontFace(family, `url(${file})`, { weight: '100 900', stretch: '75% 100%' }).load())

  const canvas = new OffscreenCanvas(WIDTH, HEIGHT)
  const pen = canvas.getContext('2d')!
  pen.imageSmoothingQuality = 'high'
  const target = new BufferTarget()
  const output = new Output({ format: new Mp4OutputFormat({ fastStart: 'in-memory' }), target })
  const source = new CanvasSource(canvas, { codec: 'avc', bitrate: 12_000_000, keyFrameInterval: 2 })
  output.addVideoTrack(source, { frameRate: FPS })
  await output.start()

  const load = async (file: string) => createImageBitmap(await (await fetch(`/frames/${file}`)).blob())
  const FADE = 24
  // Every shot starts while the one before it is still fading out.
  const starts: number[] = []
  let total = 0
  for (const shot of all) {
    starts.push(Math.max(0, total - FADE))
    total = starts.at(-1)! + shot.length
  }

  function pointer(note: Note): void {
    pen.save()
    pen.translate(note.x * WIDTH, note.y * WIDTH)
    if (note.down) {
      pen.beginPath()
      pen.arc(0, 0, 24, 0, 7)
      pen.lineWidth = 5
      pen.strokeStyle = '#ffcf4d'
      pen.stroke()
    }
    pen.scale(1.7, 1.7)
    pen.beginPath()
    for (const [x, y] of [[0, 0], [0, 17], [4.2, 13.2], [7, 19.6], [9.8, 18.4], [7.1, 12.2], [12.6, 12.2]] as const) pen.lineTo(x, y)
    pen.closePath()
    pen.fillStyle = '#14205c'
    pen.strokeStyle = '#fffaf0'
    pen.lineWidth = 1.6
    pen.fill()
    pen.stroke()
    pen.restore()
  }

  /** The words stand on a strip below the picture, so they never cover anything. */
  function words(text: string, share: number): void {
    const middle = PICTURE + (HEIGHT - PICTURE) / 2 + 2
    pen.save()
    pen.globalAlpha = share
    pen.textBaseline = 'middle'
    pen.fillStyle = '#fffaf0'
    if (text.startsWith('#')) {
      pen.fontStretch = 'condensed'
      pen.font = "800 62px 'Bricolage'"
      pen.fillText(text.slice(1), 70, middle)
      pen.fontStretch = 'normal'
      pen.font = "560 38px 'Hanken'"
      pen.textAlign = 'right'
      pen.fillText('Concept project by TabaTab', WIDTH - 70, middle)
    } else {
      pen.font = "560 40px 'Hanken'"
      pen.fillText(text, 70, middle)
    }
    pen.restore()
  }

  let melting: ImageBitmap | null = null
  let melted = 0
  let before: ImageBitmap | null = null
  let [text, since] = ['', 0]
  for (let i = 0; i < total; i++) {
    let now: Note | null = null
    for (const [s, shot] of all.entries()) {
      const frame = i - starts[s]!
      if (frame < 0 || frame >= shot.length) continue
      const note = shot[frame]!
      const picture = await load(note.file)
      if (note.melt && before) { melting = before; before = null; melted = 0 }
      pen.globalAlpha = s && frame < FADE ? (frame + 1) / FADE : 1
      pen.drawImage(picture, 0, 0, WIDTH, PICTURE)
      if (melting) {
        pen.globalAlpha = 1 - ++melted / 40
        pen.drawImage(melting, 0, 0, WIDTH, PICTURE)
        if (melted === 39) { melting.close(); melting = null }
      }
      pen.globalAlpha = 1
      before?.close()
      before = picture
      now = note
    }
    if (!now) continue
    if (now.x > 0) pointer(now)
    pen.fillStyle = '#14205c'
    pen.fillRect(0, PICTURE, WIDTH, HEIGHT - PICTURE)
    if (now.text !== text) { text = now.text; since = i }
    words(text, i < 20 ? 1 : Math.min(1, (i - since + 1) / 18))
    await source.add(i / FPS, 1 / FPS)
    if (i % 600 === 0) console.log(`${i} of ${total} frames`)
  }
  await output.finalize()
  const bytes = new Uint8Array(target.buffer!)
  let data = ''
  for (let i = 0; i < bytes.length; i += 32768) data += String.fromCharCode(...bytes.subarray(i, i + 32768))
  return { data: btoa(data), length: total / FPS }
}, shots)

const folder = join(ROOT, 'portfolio', 'film')
mkdirSync(folder, { recursive: true })
const bytes = Buffer.from(film.data, 'base64')
writeFileSync(join(folder, 'foldwell.mp4'), bytes)
console.log(`foldwell.mp4: ${film.length.toFixed(1)} s, ${(bytes.length / 1048576).toFixed(1)} MB`)
await browser.close()
