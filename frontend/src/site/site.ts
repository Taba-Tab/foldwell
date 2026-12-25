/** All public pages. Without this script every page still works, only without the model and without the light switch. */

import '@/styles/tokens.css'
import '@/styles/frame.css'
import '@/styles/plan.css'
import '@/styles/parts.css'
import '@/styles/site.css'
import '@/styles/home.css'
import '@/styles/tour.css'
import '@/styles/pay.css'
import '@/styles/pages.css'
import '@/styles/service.css'

import { goAs, startFrame } from './frame'

/** Every picture of the paper model exists by day and in the evening. */
document.addEventListener('light', (event) => {
  const mode = (event as CustomEvent<string>).detail
  const other = (address: string) => address.replaceAll(/\/(day|evening)-/g, `/${mode}-`)
  for (const source of document.querySelectorAll<HTMLSourceElement>('[data-by-light] source')) source.srcset = other(source.srcset)
  for (const image of document.querySelectorAll<HTMLImageElement>('[data-by-light] img')) image.src = other(image.getAttribute('src')!)
})

/** A town in the list lights up on the map. */
for (const row of document.querySelectorAll<HTMLElement>(':is(tr, li)[data-town]')) {
  const show = (isOn: boolean) => {
    for (const part of document.querySelectorAll(`.map [data-town='${row.dataset.town}'], .map [data-road='${row.dataset.town}']`)) part.classList.toggle('is-near', isOn)
  }
  for (const name of ['pointerenter', 'focusin']) row.addEventListener(name, () => show(true))
  for (const name of ['pointerleave', 'focusout']) row.addEventListener(name, () => show(false))
}

/** Shows the same thing with the eyes of somebody else, for example a new message in the inbox of the office. */
for (const button of document.querySelectorAll<HTMLButtonElement>('[data-go-as]')) {
  button.hidden = false
  button.addEventListener('click', () => {
    button.disabled = true
    goAs(button.dataset.goAs!, button.dataset.goal).catch(() => { button.disabled = false })
  })
}

startFrame()
if (document.querySelector('[data-ask]')) void import('./help').then((module) => module.start())
if (document.querySelector('[data-hero]')) void import('./hero').then((module) => module.start())
if (document.querySelector('[data-journey]')) void import('./journey').then((module) => module.start())
if (document.querySelector('[data-open-step]')) void import('./tour').then((module) => module.startPage())
