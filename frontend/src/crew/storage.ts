/** Keeps the day and the line of reports on the phone. IndexedDB also stores photos and survives a restart. */

import type { CrewDay, Report } from './line'

const NAME = 'foldwell-crew'
export interface StoredDay { day: CrewDay; /** Clock of the phone when the day was read */ read: number; demo: boolean }
export interface Stored { kept: StoredDay | null; line: Report[] }

const done = <T,>(wish: IDBRequest<T>) => new Promise<T>((good, bad) => { wish.onsuccess = () => good(wish.result); wish.onerror = () => bad(wish.error) })

let opened: Promise<IDBDatabase> | null = null
function open(): Promise<IDBDatabase> {
  opened ??= new Promise((good, bad) => {
    const wish = indexedDB.open(NAME, 1)
    wish.onupgradeneeded = () => { wish.result.createObjectStore('facts'); wish.result.createObjectStore('line', { keyPath: 'key' }) }
    wish.onsuccess = () => {
      // Another tab, or the button "Start over" of the demo, may want to delete everything.
      wish.result.onversionchange = () => { wish.result.close(); opened = null }
      good(wish.result)
    }
    wish.onerror = () => { opened = null; bad(wish.error) }
  })
  return opened
}

async function change(work: (facts: IDBObjectStore, line: IDBObjectStore) => void): Promise<void> {
  const db = await open()
  await new Promise<void>((good, bad) => {
    const all = db.transaction(['facts', 'line'], 'readwrite')
    all.oncomplete = () => good()
    all.onerror = () => bad(all.error)
    all.onabort = () => bad(all.error)
    work(all.objectStore('facts'), all.objectStore('line'))
  })
}

/** A private window of Safari refuses to store a Blob, but it takes the same picture as plain bytes. */
type Kept = Omit<Report, 'picture'> & { picture?: { type: string; bytes: ArrayBuffer } }
async function pack({ picture, ...report }: Report): Promise<Kept> {
  return picture ? { ...report, picture: { type: picture.type, bytes: await picture.arrayBuffer() } } : report
}
const unpack = ({ picture, ...report }: Kept): Report => (picture ? { ...report, picture: new Blob([picture.bytes], { type: picture.type }) } : report)

export async function readAll(): Promise<Stored> {
  const all = (await open()).transaction(['facts', 'line'])
  const [kept, line] = await Promise.all([done(all.objectStore('facts').get('day') as IDBRequest<StoredDay | undefined>), done(all.objectStore('line').getAll() as IDBRequest<Kept[]>)])
  return { kept: kept ?? null, line: line.map(unpack).sort((a, b) => a.seq - b.seq) }
}

export const keepDay = (kept: StoredDay | null) => change((facts) => { if (kept) facts.put(kept, 'day'); else facts.delete('day') })

/** Writes the changed reports and removes the ones that are not in the line any more. */
export async function keepLine(line: Report[], before: Report[]): Promise<void> {
  const now = new Set(line.map((report) => report.key))
  // The pictures are read first, because a transaction ends as soon as it has to wait for something else.
  const changed = await Promise.all(line.filter((report) => !before.includes(report)).map(pack))
  await change((_, store) => {
    for (const report of changed) store.put(report)
    for (const report of before) if (!now.has(report.key)) store.delete(report.key)
  })
}

export const forgetAll = () => change((facts, line) => { facts.clear(); line.clear() })
