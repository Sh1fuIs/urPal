'use client'

import { useEffect, useState } from 'react'
import { loadPrefs, prefValue, setPrefValue } from './prefs'

/** Where the island sits: hanging from the top of the screen, or on the left side when a window is under the top. */
export type Side = 'top' | 'left'

type LauncherWindow = Window & {
  chrome?: { webview?: { postMessage: (message: string) => void } }
  __urpalWantSide?: string
}
const launcher = () => window as LauncherWindow

/** A message to urPal's window (Launcher.cs). Outside it (a browser, the tests) nothing happens. */
export function postToLauncher(message: string) {
  launcher().chrome?.webview?.postMessage(message)
}

export const MOVE_ASIDE = 'urpal-move-aside'
/** Quiet island: while idle the closed island is just Pal's eyes; weather, battery and quota show on hover. */
export const QUIET = 'urpal-quiet'

function read(key: string, fallback: boolean) {
  try {
    const value = prefValue(key)
    return value === null ? fallback : value === 'on'
  } catch {
    return fallback
  }
}

/** An on/off choice kept on this PC (in urPal's own browser storage), shared by every part of the page. */
export function usePref(key: string, fallback = true): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(fallback)
  useEffect(() => {
    const update = () => setOn(read(key, fallback))
    update()
    void loadPrefs()
    window.addEventListener('urpal-prefs', update)
    return () => window.removeEventListener('urpal-prefs', update)
  }, [key, fallback])
  return [on, (next: boolean) => {
    setPrefValue(key, next ? 'on' : 'off')
  }]
}

/** The side urPal's window asks for: it watches whether an app's window lies under the top of the screen. */
export function useWantedSide(): Side {
  const [side, setSide] = useState<Side>('top')
  useEffect(() => {
    const take = (value: unknown) => setSide(value === 'left' ? 'left' : 'top')
    const listener = (event: Event) => take((event as CustomEvent).detail)
    take(launcher().__urpalWantSide)
    window.addEventListener('urpal-side', listener)
    return () => window.removeEventListener('urpal-side', listener)
  }, [])
  return side
}

export const PIN = 'urpal-pin'

/** Where you dragged the island to stay ('top' or 'left'), or null to let it move by itself. Kept on this PC. */
export function usePin(): [Side | null, (side: Side | null) => void] {
  const [pin, setPin] = useState<Side | null>(null)
  useEffect(() => {
    const update = () => {
      let value: string | null = null
      value = prefValue(PIN)
      setPin(value === 'top' || value === 'left' ? value : null)
    }
    update()
    void loadPrefs()
    window.addEventListener('urpal-prefs', update)
    return () => window.removeEventListener('urpal-prefs', update)
  }, [])
  return [pin, (side: Side | null) => {
    setPrefValue(PIN, side)
  }]
}
