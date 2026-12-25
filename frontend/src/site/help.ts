/** Questions to the guide. The plain form searches only. With this script the question is kept, and an assistant may answer it. */

import { ApiError, get, post } from '@/api/client'

interface Help { code: string; state: string }

const PAUSE = 900
const LONGEST = 60_000

function ask(form: HTMLFormElement): void {
  const problem = document.querySelector<HTMLElement>('[data-problem]')
  form.addEventListener('submit', (event) => {
    event.preventDefault()
    const button = form.querySelector('button')!
    button.disabled = true
    post<Help>('/help', { question: String(new FormData(form).get('q')) }).then(
      ({ code }) => location.assign(`/questions?answer=${code}#answer`),
      (error: unknown) => {
        button.disabled = false
        // Without a place for the message the plain search still works.
        if (!problem) return form.submit()
        problem.textContent = error instanceof ApiError ? error.message : 'That did not work. Please try again.'
        problem.hidden = false
      },
    )
  })
}

/** Looks from time to time whether the answer has arrived. After a minute the articles have to be enough. */
async function wait(code: string): Promise<void> {
  const end = Date.now() + LONGEST
  while (Date.now() < end) {
    await new Promise((done) => setTimeout(done, PAUSE))
    try {
      if ((await get<Help>(`/help/${code}`)).state !== 'waiting') return location.reload()
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return
    }
  }
}

export function start(): void {
  for (const form of document.querySelectorAll<HTMLFormElement>('[data-ask]')) ask(form)
  const waiting = document.querySelector<HTMLElement>('[data-waiting]')
  if (waiting) void wait(waiting.dataset.waiting!)
}
