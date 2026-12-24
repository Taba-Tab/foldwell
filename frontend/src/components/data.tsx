/** Data from the server for all working screens: loaded once, kept for a moment, and read again after every change. */

import { QueryClient, QueryClientProvider, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { ApiError, get } from '@/api/client'

import { ProblemNote, problemOf } from './Notice'

const client = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 5_000, refetchOnWindowFocus: true, retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500) },
  },
})

/** Puts a part of the application into the page of the server. */
export function mount(part: string, content: ReactNode): void {
  const root = document.querySelector<HTMLElement>(`#app[data-part="${part}"]`)
  if (root) createRoot(root).render(<StrictMode><QueryClientProvider client={client}>{content}</QueryClientProvider></StrictMode>)
}

export const useRead = <T,>(path: string, more: { every?: number; on?: boolean } = {}) =>
  useQuery({ queryKey: [path], queryFn: ({ signal }) => get<T>(path, signal), refetchInterval: more.every, enabled: more.on ?? true })

/** Sends a change. Everything on the screen is read again afterwards, so no list shows an old state. */
export function useSend<V, T = unknown>(work: (value: V) => Promise<T>, done?: (answer: T, value: V) => void) {
  const queries = useQueryClient()
  return useMutation({
    mutationFn: work,
    onSuccess: async (answer, value) => {
      done?.(answer, value)
      await queries.invalidateQueries()
    },
  })
}

/** Shows what was loaded, or honestly that it is loading or did not work. */
export function Loaded<T>({ from, children }: { from: { data: T | undefined; error: Error | null; isPending: boolean; refetch: () => unknown }; children: (data: T) => ReactNode }) {
  if (from.data !== undefined) return <>{children(from.data)}</>
  if (from.error) return <ProblemNote problem={problemOf(from.error)}><button type="button" className="text-button" onClick={() => void from.refetch()}>Try again</button></ProblemNote>
  return <p className="app-wait" role="status">One moment.</p>
}
