/** All public pages. Without this script every page still works, only without the model and without the light switch. */

import '@/styles/tokens.css'
import '@/styles/site.css'

const root = document.documentElement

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

menu()
lightSwitch()
if (document.querySelector('[data-hero]')) void import('./hero').then((module) => module.start())
