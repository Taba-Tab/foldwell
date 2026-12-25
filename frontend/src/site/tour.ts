/** The yellow strip of the two-minute tour. The server knows which step is open and what is done. This file keeps the words fresh. */

import { ApiError, get, post } from '@/api/client'

import { goAs } from './frame'

interface Tour { step: number; steps: { name: string; is_done: boolean }[]; task: string; done: string; is_done: boolean; button: string }

const FAILED = 'That did not work. Please try again.'
const wordsOf = (error: unknown) => (error instanceof ApiError ? error.message : FAILED)

function open(goal: string): void {
  const next = new URL(goal, location.href)
  const isHere = next.pathname === location.pathname && next.search === location.search
  location.assign(goal)
  // Only the part behind the # is different, so the browser would not load the page again.
  if (isHere) location.reload()
}

/** Opens a step as the right person. Everything before it is done by the server, through the same code that people use. */
export async function goTo(step: number): Promise<void> {
  const { goal } = await post<{ goal: string | null }>('/demo/tour', { step })
  if (goal) open(goal)
}

/** The page /tour: every step and every door opens with one button. */
export function startPage(): void {
  const problem = document.querySelector<HTMLElement>('[data-problem]')!
  const buttons = [...document.querySelectorAll<HTMLButtonElement>('main [data-open-step], main [data-as]')]
  const lock = (isLocked: boolean) => { for (const button of buttons) button.disabled = isLocked }
  for (const button of buttons) {
    button.hidden = false
    button.addEventListener('click', async () => {
      lock(true)
      problem.hidden = true
      try {
        await (button.dataset.as ? goAs(button.dataset.as) : goTo(Number(button.dataset.openStep)))
      } catch (error) {
        problem.textContent = wordsOf(error)
        problem.hidden = false
        lock(false)
      }
    })
  }
  addEventListener('pageshow', () => lock(false))
}

export function startStrip(strip: HTMLElement): void {
  const words = strip.querySelector<HTMLElement>('[data-words]')!
  const next = strip.querySelector<HTMLButtonElement>('[data-next]')!
  const steps = [...strip.querySelectorAll<HTMLButtonElement>('[data-step]')]
  const buttons = [...strip.querySelectorAll('button')]
  let tour = JSON.parse(strip.dataset.tour!) as Tour
  let timer = 0

  function show(news: Tour): void {
    tour = news
    strip.classList.toggle('is-done', tour.is_done)
    const text = (tour.is_done && tour.done) || tour.task
    if (words.textContent !== text) words.textContent = text
    next.textContent = tour.is_done ? tour.button : 'Do it for me'
    steps.forEach((button, i) => button.classList.toggle('is-done', tour.steps[i]?.is_done))
  }

  async function work(action: () => Promise<void>): Promise<void> {
    for (const button of buttons) button.disabled = true
    strip.setAttribute('aria-busy', 'true')
    try {
      await action()
    } catch (error) {
      words.textContent = wordsOf(error)
      for (const button of buttons) button.disabled = false
      strip.removeAttribute('aria-busy')
    }
  }

  async function goOn(): Promise<void> {
    if (tour.step === tour.steps.length) {
      await post('/demo/tour', { step: 0 })
      return location.assign('/proof')
    }
    if (tour.step === 1) {
      // The best moment happens on the page itself: first the change, then "Book this plan".
      const guests = document.querySelector<HTMLInputElement>('[data-sentence] [name="guests"]')
      const book = document.querySelector<HTMLElement>('[data-book]')
      if (!tour.is_done && guests && guests.value !== '120') {
        guests.value = '120'
        guests.dispatchEvent(new Event('input', { bubbles: true }))
        document.querySelector('[data-stage]')?.scrollIntoView({ block: matchMedia('(max-width: 960px)').matches ? 'center' : 'nearest' })
        return
      }
      if (tour.is_done && book && !(book as HTMLButtonElement).disabled) return book.click()
    }
    await work(() => goTo(tour.step + 1))
  }

  next.addEventListener('click', () => void goOn())
  for (const button of steps) button.addEventListener('click', () => void work(() => goTo(Number(button.dataset.step))))
  strip.querySelector('[data-leave]')!.addEventListener('click', () => void work(async () => {
    await post('/demo/tour', { step: 0 })
    strip.remove()
    document.body.classList.remove('with-tour')
    dispatchEvent(new Event('resize'))
    document.querySelector<HTMLElement>('main')?.focus()
  }))

  // After every change on the page, the strip looks whether this step is done now.
  document.addEventListener('saved', (event) => {
    const path = (event as CustomEvent<string>).detail
    if (path.startsWith('/demo/')) return
    if (tour.step === 1) {
      if (path.startsWith('/plans/')) show({ ...tour, is_done: true, steps: tour.steps.map((step, i) => (i ? step : { ...step, is_done: true })) })
      return
    }
    clearTimeout(timer)
    timer = window.setTimeout(async () => {
      const news = await get<{ tour: Tour | null }>('/demo/tour').catch(() => null)
      if (news?.tour?.step === tour.step) show(news.tour)
    }, 200)
  })
  // The buttons wait for this file, so that no press gets lost.
  const ready = () => { for (const button of buttons) button.disabled = false; strip.removeAttribute('aria-busy') }
  ready()
  // The back button can bring a page back exactly as it was left.
  addEventListener('pageshow', ready)
}
