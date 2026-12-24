/** All public pages. Without this script every page still works, only without the model and without the light switch. */

import '@/styles/tokens.css'
import '@/styles/frame.css'
import '@/styles/plan.css'
import '@/styles/site.css'
import '@/styles/tour.css'
import '@/styles/pay.css'

import { startFrame } from './frame'

startFrame()
if (document.querySelector('[data-hero]')) void import('./hero').then((module) => module.start())
if (document.querySelector('[data-open-step]')) void import('./tour').then((module) => module.startPage())
