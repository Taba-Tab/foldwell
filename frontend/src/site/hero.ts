/** The first screen: the sentence, the title block and the paper model show one and the same plan. */

import { ApiError, post } from '@/api/client'
import { type PlanView, bigPrice, cellDay, dollars, monthDay } from '@/api/plans'
import type { Mode, Room, Stage } from '@/paper'
import type { PlanDocument } from '@/plan/types'
import { complete } from '@/plan/types'

const HALF_OPEN = 0.56

export function start(): void {
  const hero = document.querySelector<HTMLElement>('[data-hero]')!
  const box = hero.querySelector<HTMLElement>('[data-stage]')!
  const form = hero.querySelector<HTMLFormElement>('[data-sentence]')!
  const block = hero.querySelector<HTMLElement>('[data-title-block]')!
  const action = hero.querySelector<HTMLAnchorElement>('[data-action]')!
  const say = hero.querySelector<HTMLElement>('[data-say]')!
  const canvas = box.querySelector('canvas')!
  const lines = box.querySelector<HTMLElement>('[data-lines]')!
  let plan = JSON.parse(box.dataset.plan!) as PlanDocument
  let stage: Stage | null = null
  let opening: Promise<void> | null = null
  let waiting: AbortController | null = null
  let isChanged = false
  const phone = matchMedia('(max-width: 960px)')
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches

  const field = (name: string) => block.querySelector<HTMLElement>(`[data-field="${name}"]`)!
  const input = (name: string) => form.elements.namedItem(name) as HTMLInputElement

  /** The model takes the room that headline, sentence and title block leave free. */
  function room(width: number, height: number): Room {
    if (phone.matches) return { box: { x: width * 0.05, y: height * 0.05, w: width * 0.9, h: height * 0.9 } }
    const home = canvas.getBoundingClientRect()
    const keepOut = [...hero.querySelectorAll<HTMLElement>('h1 span, .lead, .sentence, .title-block')].map((text) => {
      const { left, top, width: w, height: h } = text.getBoundingClientRect()
      return { x: left - home.left, y: top - home.top, w, h }
    })
    return { box: { x: width * 0.02, y: height * 0.1, w: width * 0.955, h: height * 0.875 }, keepOut }
  }

  function open(play: boolean): Promise<void> {
    opening ??= import('@/paper').then(async ({ openStage, allModels }) => {
      stage = await openStage(canvas, {
        mode: document.documentElement.dataset.light as Mode, roof: HALF_OPEN, calm, room, edge: phone.matches ? 60 : 0,
        onLost: () => { stage = null; box.classList.remove('is-ready'); if (isChanged) void drawLines() },
      })
      if (!stage) return
      showPieces(null, true)
      stage.finish()
      box.classList.add('is-ready')
      // The first picture looks like the still one. Then everything folds down and up once, so nobody misses that it can.
      if (play && scrollY < innerHeight / 2) setTimeout(() => stage?.wave(), 450)
      stage.prepare([...allModels])
      if (new URLSearchParams(location.search).has('lab')) Object.assign(window, { stage })
    })
    return opening
  }

  function showPieces(near: { x: number; y: number } | null, instantly = false): void {
    stage?.show(plan.pieces.map(complete), { ground: plan.answers.ground, near, instantly })
  }

  /** Without 3D the still picture shows the first plan only. For every other plan, the drawing from above takes its place. */
  async function drawLines(): Promise<void> {
    const view = await post<PlanView>('/plans/draw?picture=true', plan.answers, waiting?.signal)
    lines.innerHTML = view.picture
    lines.hidden = false
    box.classList.add('is-changed')
  }

  function fill(view: PlanView): void {
    field('title').textContent = view.title
    field('date').textContent = cellDay(view.document.answers.event_date)
    field('guests').textContent = String(view.document.answers.guests)
    field('tent').textContent = view.tent
    field('scale').textContent = view.scale
    field('total').innerHTML = bigPrice(view.price.total)
    field('deposit').textContent = dollars(view.price.deposit)
    field('deposit-name').textContent = view.price.pay_all_now ? 'Due now' : 'Deposit'
    const free = field('free')
    free.textContent = view.availability.free ? 'Free that day' : 'Not free that day'
    free.className = `state ${view.availability.free ? 'state-ok' : 'state-act'}`
    const { kind, guests, event_date, zip } = view.document.answers
    action.href = `/plan?${new URLSearchParams({ kind, guests: String(guests), date: event_date, zip, book: '1' })}`
    say.textContent = `${view.words} ${dollars(view.price.total)}. ${view.availability.message}`
  }

  async function draw(): Promise<void> {
    if (!form.reportValidity()) return
    waiting?.abort()
    waiting = new AbortController()
    const { signal } = waiting
    const answers = { kind: input('kind').value, guests: Number(input('guests').value), event_date: input('date').value, zip: input('zip').value }
    try {
      const view = await post<PlanView>('/plans/draw', answers, signal)
      if (signal.aborted) return
      const before = plan
      plan = view.document
      isChanged = true
      fill(view)
      await open(false)
      if (stage) showPieces(before.answers.kind === plan.answers.kind ? { x: 0, y: 0 } : null)
      else await drawLines()
    } catch (error) {
      if (signal.aborted) return
      say.textContent = error instanceof ApiError ? error.message : 'That did not work. Please try again.'
      if (error instanceof ApiError && error.problem.fields.zip) input('zip').focus()
    }
  }

  const dayText = form.querySelector<HTMLElement>('[data-day]')!
  const nameDay = () => { if (input('date').value) dayText.textContent = monthDay(input('date').value) }
  dayText.hidden = false
  nameDay()
  input('date').addEventListener('change', nameDay)

  let timer = 0
  const soon = () => { clearTimeout(timer); timer = window.setTimeout(() => void draw(), 220) }
  form.addEventListener('submit', (event) => {
    // "Draw it" opens the planner with these answers. Changes in the sentence are drawn right here.
    if (!form.reportValidity()) event.preventDefault()
  })
  form.addEventListener('change', soon)
  input('guests').addEventListener('input', soon)
  for (const button of block.querySelectorAll<HTMLButtonElement>('[data-step]')) {
    button.hidden = false
    button.addEventListener('click', () => {
      const guests = Math.min(300, Math.max(10, Number(input('guests').value) + Number(button.dataset.step)))
      input('guests').value = String(guests)
      field('guests').textContent = String(guests)
      soon()
    })
  }
  // Somebody may have been faster than this script, and some browsers keep the words of the last visit.
  const { kind, guests, event_date, zip } = plan.answers
  if (input('kind').value !== kind || Number(input('guests').value) !== guests || input('date').value !== event_date || input('zip').value !== zip) soon()

  document.addEventListener('light', (event) => {
    const mode = (event as CustomEvent<Mode>).detail
    stage?.setMode(mode)
    for (const source of box.querySelectorAll('source')) source.srcset = source.srcset.replace(/\/(day|evening)-/, `/${mode}-`)
  })

  // On a phone the model waits for the first touch. The still picture is already there.
  if (phone.matches) box.addEventListener('pointerdown', () => void open(true), { once: true })
  else (window.requestIdleCallback ?? ((work: () => void) => setTimeout(work, 200)))(() => void open(true))
}
