/** "Something is wrong": one tap for the kind, a few words and a photo if there is time for them */

import { type FormEvent, useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { Screen, findStop } from './App'
import { Camera, Picture } from './Photos'
import { phone } from './phone'
import { PROBLEMS } from './words'

export function Wrong() {
  const stop = findStop(useParams().id)
  const go = useNavigate()
  const [kind, setKind] = useState('')
  const [photo, setPhoto] = useState<Blob | null>(null)
  if (!stop) return <Screen title="This stop is gone" back="/crew">{null}</Screen>
  const back = `/crew/stops/${stop.id}`
  function send(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const text = String(new FormData(event.currentTarget).get('text') ?? '').trim()
    const name = PROBLEMS.find(([code]) => code === kind)?.[1] ?? ''
    phone.report(stop!, 'problem', { problem: kind, text: text || `${name}. No details.` })
    if (photo) phone.report(stop!, 'photo', { purpose: 'problem', picture: photo, text })
    void go(back, { replace: true })
  }
  if (!kind) {
    return (
      <Screen title="Something is wrong" lead={stop.title} back={back}>
        <ul className="crew-choices">{PROBLEMS.map(([code, name]) => <li key={code}><button type="button" className="crew-button" onClick={() => setKind(code)}>{name}</button></li>)}</ul>
        <p className="crew-hint">If somebody is hurt or in danger, call 911 first.</p>
      </Screen>
    )
  }
  return (
    <Screen title={PROBLEMS.find(([code]) => code === kind)![1]} lead={stop.title} back={back}>
      <form className="crew-form" onSubmit={send}>
        <label className="field"><span>What happened? <small>A few words are enough</small></span><textarea name="text" maxLength={600} /></label>
        {photo && <figure className="crew-picture"><Picture photo={photo} label="Your photo" /></figure>}
        <Camera onPhoto={setPhoto}>{photo ? 'Take another photo' : 'Add a photo'}</Camera>
        <button className="crew-button is-main">Tell the office</button>
        <button type="button" className="text-button" onClick={() => setKind('')}>It is something else</button>
      </form>
    </Screen>
  )
}
