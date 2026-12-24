/** The end of a stop: the customer signs on the phone, or nobody was there. */

import { type FormEvent, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { Signature, type SignatureLines } from '@/components/Signature'

import { Screen, findStop } from './App'
import { Camera, Picture } from './Photos'
import { numbersOf, stateOf } from './line'
import { phone, usePhone } from './phone'

export function Finish() {
  const { line } = usePhone()
  const stop = findStop(useParams().id)
  const go = useNavigate()
  const [lines, setLines] = useState<SignatureLines>([])
  if (!stop) return <Screen title="This stop is gone" back="/crew">{null}</Screen>
  const isOver = stateOf(stop, line) === 'done'
  const counted = Object.entries(numbersOf(stop, line, 'count'))
  const [missing, damaged] = [stop.items.reduce((sum, item) => sum + item.count - (counted.find(([code]) => code === item.code)?.[1].back ?? item.count), 0), counted.reduce((sum, [, value]) => sum + value.damaged, 0)]
  const pieces = stop.items.reduce((sum, item) => sum + item.count, 0)
  function sign(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const name = String(new FormData(event.currentTarget).get('name') ?? '').trim()
    phone.report(stop!, 'sign', { name, signature: lines })
    void go(`/crew/stops/${stop!.id}`, { replace: true })
  }
  return (
    <Screen title="Please sign here" lead={stop.title} back={`/crew/stops/${stop.id}`}>
      {isOver ? <p className="crew-empty">This stop is signed already.</p> : (
        <form className="crew-form" onSubmit={sign}>
          <p className="sign-text">{stop.kind === 'delivery'
            ? `Foldwell has brought ${pieces.toLocaleString('en-US')} pieces${stop.set_up_furniture ? ' and set up everything as on the plan' : '. Tents, floors and stages stand as on the plan'}.`
            : missing || damaged ? `Foldwell takes back ${(pieces - missing).toLocaleString('en-US')} of ${pieces.toLocaleString('en-US')} pieces. ${[missing && `${missing} missing`, damaged && `${damaged} damaged`].filter(Boolean).join(', ')}. The office writes to you before anything is charged.`
            : `Foldwell takes back all ${pieces.toLocaleString('en-US')} pieces.`}</p>
          <label className="field"><span>Name</span><input name="name" required minLength={2} maxLength={120} autoComplete="off" defaultValue={stop.customer} /></label>
          <Signature lines={lines} onChange={setLines} label="Sign with a finger" />
          <button className="crew-button is-main">Done, all signed</button>
        </form>
      )}
      {!isOver && <Link className="crew-button" to={`/crew/stops/${stop.id}/nobody`}>Nobody is here</Link>}
    </Screen>
  )
}

export function Nobody() {
  const stop = findStop(useParams().id)
  const go = useNavigate()
  const [photo, setPhoto] = useState<Blob | null>(null)
  const [isSure, setSure] = useState(false)
  if (!stop) return <Screen title="This stop is gone" back="/crew">{null}</Screen>
  function save(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    if (!photo && !isSure) return setSure(true)
    const text = String(new FormData(event.currentTarget).get('text') ?? '').trim()
    if (photo) phone.report(stop!, 'photo', { purpose: 'nobody', picture: photo, text })
    phone.report(stop!, 'nobody', { text })
    void go(`/crew/stops/${stop!.id}`, { replace: true })
  }
  return (
    <Screen title="Nobody is here" lead={stop.title} back={`/crew/stops/${stop.id}/sign`}>
      <form className="crew-form" onSubmit={save}>
        <p>Take a photo of the place, so everybody can see how you left it.</p>
        {photo && <figure className="crew-picture"><Picture photo={photo} label="Your photo" /></figure>}
        <Camera isMain={!photo} onPhoto={setPhoto}>{photo ? 'Take another photo' : 'Take a photo'}</Camera>
        <label className="field"><span>What should the office know? <small>If you like</small></span><textarea name="text" maxLength={600} placeholder="The chairs stand under the roof beside the garage." /></label>
        {isSure && !photo && <p className="notice notice-act" role="alert">There is no photo yet. Without one, nobody can see how you left the place.</p>}
        <button className={`crew-button${photo ? ' is-main' : ''}`}>{isSure && !photo ? 'Finish without a photo' : 'Finish this stop'}</button>
      </form>
    </Screen>
  )
}
