'use client'

import { useEffect, useState } from 'react'
import { usePref } from './launcher'

/** "Hide until I need it": the island stays out of sight until the pointer is pushed against the top or left edge. */
export const SUMMON = 'urpal-summon'
/** Hide the island while a full-screen app (a game, a video, a presentation) is in front. On unless switched off. */
export const FULLSCREEN = 'urpal-fullscreen'

type ScreenWindow = Window & { __urpalFull?: boolean; __urpalEdge?: boolean }

/** What urPal's window (Launcher.cs) reports: a full-screen app in front, and the pointer at the screen's edge. */
export function useScreen() {
  const [screen, setScreen] = useState({ full: false, edge: false })
  useEffect(() => {
    const read = () => {
      const w = window as ScreenWindow
      setScreen({ full: !!w.__urpalFull, edge: !!w.__urpalEdge })
    }
    read()
    window.addEventListener('urpal-screen', read)
    return () => window.removeEventListener('urpal-screen', read)
  }, [])
  return screen
}

/**
 * Whether the island should be out of sight right now. It always shows while open, while something needs you and
 * during its greeting. Over a full-screen app it hides; with "Hide until I need it" it also hides while idle, and
 * comes back when the pointer touches the edge, staying until the pointer has left it for a moment.
 */
export function useAway({ open, hovered, needsYou, working, intro }:
  { open: boolean; hovered: boolean; needsYou: boolean; working: boolean; intro: boolean }) {
  const { full, edge } = useScreen()
  const [summon] = usePref(SUMMON, false)
  const [overFull] = usePref(FULLSCREEN, true)
  const [called, setCalled] = useState(false)
  useEffect(() => { if (edge && summon) setCalled(true) }, [edge, summon])
  useEffect(() => {
    if (!called || edge || hovered || open) return
    const timer = window.setTimeout(() => setCalled(false), 1500)
    return () => window.clearTimeout(timer)
  }, [called, edge, hovered, open])
  if (open || needsYou || intro) return false
  if (summon && (called || hovered)) return false
  if (full && overFull) return true
  return summon && !working
}
