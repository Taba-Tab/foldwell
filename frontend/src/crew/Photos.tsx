/** Photos: made small on the phone, stored there, and sent when there is a signal */

import { type ReactNode, useEffect, useState } from 'react'

import { smallPhoto } from '@/api/photos'

import { type CrewStop, type Report } from './line'
import { phone, usePhone } from './phone'
import sample from './sample.webp'

/** The camera of the phone. In the demo, one more button takes a picture of the paper model. */
export function Camera({ children, onPhoto, isMain = false }: { children: ReactNode; onPhoto: (photo: Blob) => void; isMain?: boolean }) {
  const { demo } = usePhone()
  const [problem, setProblem] = useState('')
  async function take(source: Blob | undefined): Promise<void> {
    if (!source) return
    try {
      onPhoto(await smallPhoto(source))
      setProblem('')
    } catch {
      setProblem('This picture cannot be read. Please take another one.')
    }
  }
  return (
    <>
      <label className={`crew-button camera${isMain ? ' is-main' : ''}`}>
        <input type="file" accept="image/*" capture="environment" onChange={(event) => { void take(event.target.files?.[0]); event.target.value = '' }} />
        {children}
      </label>
      {demo && <button type="button" className="text-button" onClick={() => void fetch(sample).then((answer) => answer.blob()).then(take)}>No camera here? Use a sample picture</button>}
      {problem && <p className="field-problem" role="alert">{problem}</p>}
    </>
  )
}

export function Picture({ photo, label }: { photo: Blob; label: string }) {
  const [address, setAddress] = useState('')
  useEffect(() => {
    const url = URL.createObjectURL(photo)
    setAddress(url)
    return () => URL.revokeObjectURL(url)
  }, [photo])
  return address ? <img src={address} alt={label} /> : null
}

const WHAT: Record<string, string> = { setup: 'The finished place', problem: 'A problem', nobody: 'Nobody was there', damage: 'Damage', return: 'What came back' }

export function Photos({ stop }: { stop: CrewStop }) {
  const { line, isReached } = usePhone()
  const own = line.filter((report): report is Report & { picture: Blob } => report.stop === stop.id && report.kind === 'photo' && Boolean(report.picture))
  const known = new Set(own.map((report) => report.key))
  const others = stop.photos.filter((photo) => !known.has(photo.key))
  const purpose = stop.kind === 'delivery' ? 'setup' : 'damage'
  return (
    <div className="crew-photos">
      <Camera isMain onPhoto={(picture) => phone.report(stop, 'photo', { purpose, picture })}>{stop.kind === 'delivery' ? 'Photo of the finished place' : 'Photo of a damage'}</Camera>
      <p className="crew-hint">{stop.kind === 'delivery' ? 'The customer sees this photo.' : 'The office sees this photo first.'} It is made smaller, and the place where it was taken is removed.</p>
      {own.length + others.length === 0 && <p className="crew-empty">No photos yet.</p>}
      <ul>
        {own.map((report) => <li key={report.key}><Picture photo={report.picture} label={WHAT[report.purpose ?? ''] ?? 'Photo'} /><span>{report.outcome === 'waiting' ? 'On this phone' : report.outcome === 'refused' ? 'Not accepted' : 'In the office'}</span></li>)}
        {isReached && others.map((photo) => <li key={photo.key}><img src={`/api/crew/files/${photo.id}`} alt={WHAT[photo.purpose] ?? 'Photo'} loading="lazy" /><span>In the office</span></li>)}
      </ul>
      {!isReached && others.length > 0 && <p className="crew-hint">{others.length === 1 ? 'One more photo is' : `${others.length} more photos are`} in the office. You see them again with a signal.</p>}
    </div>
  )
}
