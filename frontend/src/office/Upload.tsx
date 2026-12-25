/** A picture for the website. The server paints it again, so nothing hidden comes along. */

import { type ChangeEvent, type ReactNode, useState } from 'react'

import { ApiError, type Problem, post } from '@/api/client'
import { smallPhoto } from '@/api/photos'
import { ProblemNote } from '@/components/Notice'

/** Above this size the picture is made smaller before it is sent. */
const LARGE = 7_000_000
const UNREADABLE: Problem = { code: 'no_picture', message: 'This is not a picture that we can read. Please use JPG, PNG or WebP.', fields: {}, number: '' }

export function PictureButton({ children, onPicture }: { children: ReactNode; onPicture: (id: number) => Promise<unknown> }) {
  const [problem, setProblem] = useState<Problem | null>(null)
  const [isBusy, setBusy] = useState(false)
  async function take(event: ChangeEvent<HTMLInputElement>): Promise<void> {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setBusy(true)
    setProblem(null)
    try {
      const body = new FormData()
      body.append('file', file.size > LARGE ? await smallPhoto(file) : file, 'picture')
      await onPicture((await post<{ id: number }>('/office/uploads', body)).id)
    } catch (error) {
      setProblem(error instanceof ApiError ? error.problem : UNREADABLE)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <label className="small-button file-button">
        {isBusy ? 'One moment' : children}
        <input type="file" accept="image/jpeg,image/png,image/webp" disabled={isBusy} onChange={(event) => void take(event)} />
      </label>
      {problem && <ProblemNote problem={problem} />}
    </>
  )
}
