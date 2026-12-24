// The crew view opens without a signal. This file keeps its page and its built files on the phone, and nothing else.
// Lists, reports and photos are kept by the app itself, see frontend/src/crew/storage.ts.

const KEPT = 'foldwell-crew-{{ version }}'
const PAGE = '/crew/kept-page'
const FILES = {{ files | json }}

addEventListener('install', (event) => {
  event.waitUntil(caches.open(KEPT).then((cache) => cache.addAll([PAGE, ...FILES])).then(() => skipWaiting()))
})

addEventListener('activate', (event) => {
  const old = (names) => names.filter((name) => name.startsWith('foldwell-crew-') && name !== KEPT)
  event.waitUntil(caches.keys().then((names) => Promise.all(old(names).map((name) => caches.delete(name)))).then(() => clients.claim()))
})

addEventListener('fetch', (event) => {
  const { request } = event
  const address = new URL(request.url)
  if (request.method !== 'GET' || address.origin !== location.origin) return
  if (request.mode === 'navigate') event.respondWith(page(request))
  else if (FILES.includes(address.pathname)) event.respondWith(caches.match(address.pathname).then((kept) => kept ?? fetch(request)))
})

// With a signal the newest page counts. Without one, or when it is too slow, the kept page opens after three seconds.
async function page(request) {
  const kept = await caches.match(PAGE)
  try {
    const answer = await fetch(request, kept ? { signal: AbortSignal.timeout(3000) } : {})
    return answer.status < 500 ? answer : (kept ?? answer)
  } catch {
    return kept ?? Response.error()
  }
}
