import { type Browser, type Page, chromium } from '@playwright/test'

export const SITE = process.env.SITE ?? 'http://127.0.0.1:8055'

/** Chrome with the real graphics card. Software rendering would be slow and would look different. */
export function launch(): Promise<Browser> {
  return chromium.launch({
    channel: 'chrome',
    headless: true,
    args: ['--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist', '--force_high_performance_gpu', '--hide-scrollbars'],
  })
}

/** Waits until the model stands still, all pictures are loaded and two more frames have passed. */
export async function settled(page: Page): Promise<void> {
  await page.waitForFunction(() => {
    const models = [...document.querySelectorAll<HTMLElement>('canvas')].filter((canvas) => canvas.offsetParent && canvas.closest('.is-ready, [data-model]'))
    return models.every((canvas) => canvas.dataset.paper === 'still') && [...document.images].every((image) => image.complete || image.loading === 'lazy') && document.fonts.status === 'loaded'
  }, null, { timeout: 60_000 })
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
}
