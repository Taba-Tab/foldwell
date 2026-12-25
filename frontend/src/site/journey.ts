/** The home page: the drawing gets the stamp of every step that the reader has reached. */

export function start(): void {
  const journey = document.querySelector<HTMLElement>('[data-journey]')!
  const steps = [...journey.querySelectorAll('[data-step]')]
  const stamps = [...journey.querySelectorAll('[data-stamp]')]
  const show = (count: number) => stamps.forEach((stamp, i) => stamp.classList.toggle('is-on', i < count))
  journey.classList.add('is-live')
  // A step counts as soon as its headline has passed the lower third of the window.
  const look = () => show(steps.filter((step) => step.getBoundingClientRect().top < innerHeight * 0.62).length)
  let isWaiting = false
  document.addEventListener('scroll', () => {
    if (isWaiting) return
    isWaiting = true
    requestAnimationFrame(() => { isWaiting = false; look() })
  }, { passive: true })
  look()
}
