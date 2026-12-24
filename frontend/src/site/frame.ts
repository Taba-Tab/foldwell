/** What every page shares: the menu, the switch for day and evening, and the bar of the demo. */

import { ApiError, post } from '@/api/client'

const root = document.documentElement
const HOMES: Record<string, string> = { visitor: '/', customer: '/portal', crew: '/crew', office: '/office', owner: '/office' }

function menu(): void {
  const button = document.querySelector<HTMLButtonElement>('.nav-toggle')
  if (!button) return
  const narrow = matchMedia('(max-width: 960px)')
  const adapt = () => { button.hidden = !narrow.matches }
  narrow.addEventListener('change', adapt)
  adapt()
  button.addEventListener('click', () => button.setAttribute('aria-expanded', String(button.getAttribute('aria-expanded') !== 'true')))
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && button.getAttribute('aria-expanded') === 'true') {
      button.setAttribute('aria-expanded', 'false')
      button.focus()
    }
  })
}

/** Day or evening. The choice is kept in a cookie, so the server sends the next page in the right light at once. */
function lightSwitch(): void {
  const button = document.querySelector<HTMLButtonElement>('.light-switch')
  if (!button) return
  button.hidden = false
  button.addEventListener('click', () => {
    const mode = root.dataset.light === 'evening' ? 'day' : 'evening'
    root.dataset.light = mode
    button.setAttribute('aria-pressed', String(mode === 'evening'))
    document.cookie = `light=${mode}; path=/; max-age=31536000; samesite=lax`
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', mode === 'evening' ? '#0d1650' : '#1a35b8')
    document.dispatchEvent(new CustomEvent('light', { detail: mode }))
  })
}

/** Opens the demo company as somebody else. There is no password, because everybody in it is invented. */
export async function goAs(role: string, goal = HOMES[role] ?? '/'): Promise<void> {
  await post('/demo/role', { role })
  location.assign(goal)
}

/** The lists and reports on the crew's phone belong to the old copy, so they go with it. */
function clearPhone(): Promise<void> {
  localStorage.removeItem('crew-seen')
  return new Promise((done) => {
    const wish = indexedDB.deleteDatabase('foldwell-crew')
    wish.onsuccess = wish.onerror = wish.onblocked = () => done()
  })
}

function demoBar(): void {
  const bar = document.querySelector<HTMLElement>('[data-demo]')
  if (!bar) return
  const copy = bar.querySelector<HTMLElement>('[data-copy]')!
  const buttons = [...bar.querySelectorAll<HTMLButtonElement>('button')]
  const work = async (action: () => Promise<void>) => {
    for (const button of buttons) button.disabled = true
    try {
      await action()
    } catch (error) {
      copy.hidden = false
      copy.querySelector('span')!.textContent = error instanceof ApiError ? error.message : 'That did not work. Please try again.'
      for (const button of buttons) button.disabled = false
    }
  }
  bar.querySelector<HTMLElement>('[data-roles]')!.hidden = false
  for (const button of buttons) {
    const role = button.dataset.as
    button.addEventListener('click', () => void work(async () => {
      if (role) return goAs(role)
      await post('/demo/reset')
      await clearPhone()
      location.assign(HOMES[bar.dataset.role ?? ''] ?? '/')
    }))
  }
  document.addEventListener('own-copy', () => { copy.hidden = false })
  // The back button can bring a page back exactly as it was left.
  addEventListener('pageshow', () => { for (const button of buttons) button.disabled = false })
}

export function startFrame(): void {
  menu()
  lightSwitch()
  demoBar()
  const strip = document.querySelector<HTMLElement>('[data-tour]')
  if (strip) void import('./tour').then((tour) => tour.startStrip(strip))
}
