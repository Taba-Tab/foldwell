/** The page "Try to break it": starts the attacks on the server and shows what really happened. */

import '@/styles/tokens.css'
import '@/styles/frame.css'
import './proof.css'

import { ApiError } from '@/api/client'
import { attack, type Run } from '@/api/proof'
import { startFrame } from '@/site/frame'

import { el } from './dom'
import { sheet } from './sheet'
import { milliseconds } from './timeline'

const find = <Kind extends HTMLElement>(place: ParentNode, selector: string) => place.querySelector<Kind>(selector)!
const sections = [...document.querySelectorAll<HTMLElement>('[data-attack]')]
const sum = find(document, '[data-sum]')
const voice = find(document, '[data-say]')
const all = find<HTMLButtonElement>(document, '[data-all]')
const buttons = [all, ...sections.map((section) => find<HTMLButtonElement>(section, '[data-run]'))]
const results = new Map<string, Run>()

const verdict = (run: Run) => (run.ok ? 'Held' : 'Broke')

function lock(isLocked: boolean): void {
  for (const button of buttons) button.disabled = isLocked
}

function setMark(slug: string, words: string, tone = ''): void {
  const mark = find(document, `[data-mark="${slug}"]`)
  mark.className = `state ${tone}`
  mark.textContent = words
}

function showSum(): void {
  const runs = [...results.values()]
  const held = runs.filter((run) => run.ok).length
  const took = milliseconds(runs.reduce((time, run) => time + run.milliseconds, 0))
  sum.textContent = runs.length === 1 ? `${held} of 1 held. It took ${took}.` : `${held} of ${runs.length} held. Together they took ${took}.`
}

/** Runs one attack. Returns false when the server did not want to run it, for example after too many runs. */
async function run(section: HTMLElement): Promise<boolean> {
  const slug = section.dataset.attack!
  const place = find(section, '[data-result]')
  const button = find<HTMLButtonElement>(section, '[data-run]')
  const before = results.get(slug)
  section.classList.add('is-running')
  setMark(slug, 'Running', 'state-wait')
  try {
    const news = await attack(slug, section.querySelector('textarea')?.value)
    results.set(slug, news)
    place.replaceChildren(sheet(news))
    setMark(slug, `${verdict(news)}, ${milliseconds(news.milliseconds)}`, news.ok ? '' : 'state-act')
    find(button, '[data-word]').textContent = 'Try it again'
    voice.textContent = `${find(section, 'h2').textContent}: ${verdict(news)} after ${news.milliseconds} milliseconds.`
    showSum()
    return true
  } catch (error) {
    const words = error instanceof ApiError ? error.message : 'That did not work. Please try again.'
    place.replaceChildren(el('p', 'notice', words))
    place.firstElementChild!.setAttribute('role', 'alert')
    setMark(slug, before ? verdict(before) : 'Not run', 'state-off')
    return false
  } finally {
    section.classList.remove('is-running')
  }
}

async function work(chosen: HTMLElement[]): Promise<void> {
  lock(true)
  for (const section of chosen) if (!(await run(section))) break
  lock(false)
}

startFrame()
find(document, '[data-start]').hidden = false
for (const field of document.querySelectorAll<HTMLElement>('[data-field]')) field.hidden = false
for (const section of sections) {
  const button = find<HTMLButtonElement>(section, '[data-run]')
  button.hidden = false
  button.addEventListener('click', async () => {
    await work([section])
    button.focus({ preventScroll: true })
    // On a phone the result stands below the words.
    const place = find(section, '[data-result]')
    if (place.getBoundingClientRect().top > innerHeight * 0.6) place.scrollIntoView({ behavior: 'smooth' })
  })
}
all.addEventListener('click', async () => {
  await work(sections)
  all.textContent = 'Run all eight again'
  all.focus({ preventScroll: true })
})
