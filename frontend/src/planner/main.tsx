import '@/styles/tokens.css'
import '@/styles/frame.css'
import '@/styles/plan.css'
import '@/styles/parts.css'

import { createRoot } from 'react-dom/client'

import type { PlanView } from '@/api/plans'
import { Guard } from '@/components/Guard'
import { startFrame } from '@/site/frame'

import { Planner } from './Planner'

startFrame()
const root = document.querySelector<HTMLElement>('#app[data-part="planner"]')
if (root) {
  const first = JSON.parse(root.dataset.view!) as PlanView
  createRoot(root).render(<Guard><Planner first={first} startBooking={new URLSearchParams(location.search).has('book')} /></Guard>)
}
