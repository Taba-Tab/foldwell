/** Data from the server for all working screens: loaded once, kept for a moment, and read again after every change. */

import { QueryClient, QueryClientProvider, keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { ApiError, get } from '@/api/client'

import { Guard } from './Guard'
import { ProblemNote, problemOf } from './Notice'

const client = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 5_000, refetchOnWindowFocus: true, retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500) },
  },
})

/** Puts a part of the application into the page of the server. */
export function mount(part: string, content: ReactNode): void {
  const root = document.querySelector<HTMLElement>(`#app[data-part="${part}"]`)
  if (root) createRoot(root).render(<StrictMode><QueryClientProvider client={client}><Guard>{content}</Guard></QueryClientProvider></StrictMode>)
}

interface Reading {
  every?: number
  on?: boolean
  /** For lists with a search: the old rows stay until the new ones are here, so nothing jumps while somebody types. */
  keeps?: boolean
}

export const useRead = <T,>(path: string, { every, on = true, keeps = false }: Reading = {}) =>
  useQuery({ queryKey: [path], queryFn: ({ signal }) => get<T>(path, signal), refetchInterval: every, enabled: on, placeholderData: keeps ? keepPreviousData : undefined })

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
