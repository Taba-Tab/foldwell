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

/** For a page that was kept on the phone: its own secret is old, and the session of the server knows the right one. */
export const setCsrf = (secret: string) => { csrf = secret }

export const OFFLINE: Problem = { code: 'offline', message: 'We cannot reach our server at the moment. Nothing is lost. Please try again.', fields: {}, number: '' }

async function ask(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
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
  // From the first change on, a visitor of the demo works in their own copy. The bar at the top says so.
  if (answer.headers.has('X-Own-Copy')) document.dispatchEvent(new Event('own-copy'))
  if (method !== 'GET' && answer.ok) document.dispatchEvent(new CustomEvent('saved', { detail: path }))
  return answer
}

const isJson = (answer: Response) => (answer.headers.get('Content-Type') ?? '').includes('json')
const refused = async (answer: Response) => new ApiError(answer.status, (isJson(answer) ? ((await answer.json()) as { error?: Problem }).error : undefined) ?? OFFLINE)

export async function send<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const answer = await ask(method, path, body, signal)
  if (!answer.ok) throw await refused(answer)
  return (isJson(answer) ? await answer.json() : null) as T
}

/** A file that the server makes for exactly this request, for example the plan as a PDF. */
export async function download(path: string, body: unknown, name: string): Promise<void> {
  const answer = await ask('POST', path, body)
  if (!answer.ok) throw await refused(answer)
  const link = document.createElement('a')
  link.href = URL.createObjectURL(await answer.blob())
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000)
}

export const get = <T>(path: string, signal?: AbortSignal) => send<T>('GET', path, undefined, signal)
export const post = <T>(path: string, body: unknown = {}, signal?: AbortSignal) => send<T>('POST', path, body, signal)
export const put = <T>(path: string, body: unknown) => send<T>('PUT', path, body)
export const remove = <T>(path: string) => send<T>('DELETE', path)
