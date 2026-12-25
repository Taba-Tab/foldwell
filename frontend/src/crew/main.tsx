import '@/styles/tokens.css'
import '@/styles/frame.css'
import '@/styles/plan.css'
import '@/styles/parts.css'
import '@/styles/paper.css'
import './crew.css'

import { mount } from '@/components/data'
import { startFrame } from '@/site/frame'

import { App } from './App'
import { canBlock, phone } from './phone'

startFrame()
// The page and its built files stay on the phone, so the view opens without a signal.
if (import.meta.env.PROD && 'serviceWorker' in navigator) void navigator.serviceWorker.register('/crew-worker.js', { scope: '/crew' }).catch(() => undefined)
void phone.start()
// On a phone the strip of the tour carries the switch "No signal". On wide screens it stands beside the phone.
const signal = document.querySelector<HTMLInputElement>('[data-signal]')
if (signal) {
  const show = () => { signal.checked = phone.state.isBlocked; signal.disabled = !canBlock(phone.state) }
  show()
  phone.subscribe(show)
  signal.addEventListener('change', () => phone.block(signal.checked))
}
mount('crew', <App />)
