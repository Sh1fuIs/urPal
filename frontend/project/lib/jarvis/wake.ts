'use client'

import { useEffect, useRef } from 'react'
import { usePref } from './launcher'
import { library } from './library'

/** The switch in the main window: "Hey Pal" turns voice mode on. Off until the user wants it, as the microphone stays on for it. */
export const WAKE = 'urpal-wake'
const AGAIN_MS = 5000

/** Asks the backend (wake.py) to listen for "Hey Pal" for as long as `free`, and calls `then` when it was said. Nobody asking closes the microphone there. */
export function useWakeWord(free: boolean, then: () => void) {
  const [wanted] = usePref(WAKE, false)
  const start = useRef(then)
  useEffect(() => { start.current = then })
  useEffect(() => {
    if (!wanted || !free) return
    let live = true
    void (async () => {
      while (live) {
        const got = await library<{ woke: boolean; waiting: boolean }>('wake').catch(() => null)
        if (!live) return
        if (got?.woke) start.current()
        // No microphone, no listener, or urPal is busy: not at once again.
        if (!got?.waiting) await new Promise(done => window.setTimeout(done, AGAIN_MS))
      }
    })()
    return () => { live = false }
  }, [wanted, free])
}
