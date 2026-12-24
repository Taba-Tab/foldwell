import { useEffect, useState } from 'react'

export type Mode = 'day' | 'evening'

/** Day or evening, as the switch in the header says */
export function useLight(): Mode {
  const [mode, setMode] = useState(() => (document.documentElement.dataset.light === 'evening' ? 'evening' : 'day') as Mode)
  useEffect(() => {
    const change = (event: Event) => setMode((event as CustomEvent<Mode>).detail)
    document.addEventListener('light', change)
    return () => document.removeEventListener('light', change)
  }, [])
  return mode
}

export function useMedia(query: string): boolean {
  const [matches, setMatches] = useState(() => matchMedia(query).matches)
  useEffect(() => {
    const list = matchMedia(query)
    const change = () => setMatches(list.matches)
    change()
    list.addEventListener('change', change)
    return () => list.removeEventListener('change', change)
  }, [query])
  return matches
}
