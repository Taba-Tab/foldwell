/**
 * Lighthouse for phones on three public pages, three runs each. The middle one counts.
 *
 *   node tools/lighthouse.ts          (SITE=http://127.0.0.1:8057 for another address)
 *
 * The app must run with LIST_IN_SEARCH=true. Otherwise the page asks search engines to stay away, and the search value is low on purpose.
 */
import { mkdirSync, writeFileSync } from 'node:fs'

import { launch as launchChrome } from 'chrome-launcher'
import lighthouse, { desktopConfig } from 'lighthouse'

import { SITE } from './browser.ts'

const PAGES = { home: '/', item: '/rentals/tents/tent-40-by-60-ft', area: '/areas/encinitas' }
const PARTS = ['performance', 'accessibility', 'best-practices', 'seo']
const isWide = process.argv.includes('desktop')
mkdirSync('../.shots', { recursive: true })

for (const [name, path] of Object.entries(PAGES)) {
  const runs = []
  for (let i = 0; i < 3; i++) {
    const chrome = await launchChrome({ chromeFlags: ['--headless=new', '--enable-gpu', '--use-angle=d3d11', '--ignore-gpu-blocklist'] })
    const result = await lighthouse(SITE + path, { port: chrome.port, output: 'json', onlyCategories: PARTS }, isWide ? desktopConfig : undefined)
    chrome.kill()
    runs.push(result!)
  }
  runs.sort((a, b) => (a.lhr.categories.performance!.score ?? 0) - (b.lhr.categories.performance!.score ?? 0))
  const { lhr, report } = runs[1]!
  writeFileSync(`../.shots/lighthouse-${name}.json`, report as string)
  const value = (id: string) => lhr.audits[id]!.displayValue ?? ''
  console.log(name.padEnd(6), PARTS.map((part) => `${part} ${Math.round((lhr.categories[part]!.score ?? 0) * 100)}`).join('   '),
    `  (performance of all runs: ${runs.map((run) => Math.round((run.lhr.categories.performance!.score ?? 0) * 100)).join(', ')})`)
  console.log(`       first picture ${value('first-contentful-paint')}, largest ${value('largest-contentful-paint')}, blocked ${value('total-blocking-time')}, shift ${value('cumulative-layout-shift')}, size ${value('total-byte-weight')}`)
  for (const audit of Object.values(lhr.audits)) if (audit.score !== null && audit.score < 0.9 && !['performance'].includes(audit.id)) console.log(`       ${audit.id}: ${audit.score} ${audit.displayValue ?? ''}`)
}
