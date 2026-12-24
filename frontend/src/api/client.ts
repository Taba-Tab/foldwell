/** Talks to the server: one error form, and the second secret (CSRF) with every change. */

export interface Problem {
  code: string
  message: string
  fields: Record<string, string>
  number: string
  [more: string]: unknown
}

export class ApiError extends Error {
  constructor(readonly status: number, readonly problem: Problem) {
    super(problem.message)
  }
}

const meta = document.querySelector<HTMLMetaElement>('meta[name="csrf"]')
let csrf = meta?.content ?? ''

export const OFFLINE: Problem = { code: 'offline', message: 'We cannot reach our server at the moment. Nothing is lost. Please try again.', fields: {}, number: '' }

export async function send<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (method !== 'GET') headers['X-CSRF-Token'] = csrf
  if (body !== undefined && !(body instanceof FormData)) headers['Content-Type'] = 'application/json'
  let answer: Response
  try {
    answer = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body), signal })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, OFFLINE)
  }
  csrf = answer.headers.get('X-CSRF-Token') ?? csrf
  const data = (answer.headers.get('Content-Type') ?? '').includes('json') ? await answer.json() : null
  if (!answer.ok) throw new ApiError(answer.status, (data as { error?: Problem } | null)?.error ?? OFFLINE)
  return data as T
}

export const get = <T>(path: string, signal?: AbortSignal) => send<T>('GET', path, undefined, signal)
export const post = <T>(path: string, body: unknown = {}, signal?: AbortSignal) => send<T>('POST', path, body, signal)
export const put = <T>(path: string, body: unknown) => send<T>('PUT', path, body)
export const remove = <T>(path: string) => send<T>('DELETE', path)
