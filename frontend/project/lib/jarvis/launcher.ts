'use client'

import { useEffect, useState } from 'react'
import { loadPrefs, prefValue, setPrefValue } from './prefs'

type LauncherWindow = Window & {
  chrome?: { webview?: { postMessage: (message: string) => void } }
}
const launcher = () => window as LauncherWindow

/** A message to urPal's window (Launcher.cs). Outside it (a browser, the tests) nothing happens. */
export function postToLauncher(message: string) {
  launcher().chrome?.webview?.postMessage(message)
}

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

/** A choice of several kept on this PC: the first until another is picked. of: always the same list, not made anew each time. */
export function useChoice<T extends string>(key: string, of: readonly T[]): [T, (next: T) => void] {
  const [now, setNow] = useState<T>(of[0])
  useEffect(() => {
    const update = () => setNow(of.find(one => one === prefValue(key)) ?? of[0])
    update()
    void loadPrefs()
    window.addEventListener('urpal-prefs', update)
    return () => window.removeEventListener('urpal-prefs', update)
  }, [key, of])
  return [now, (next: T) => setPrefValue(key, next)]
}

/** urPal's cursor on the screen (Buddy.cs, cursors.py): the one that turns into what's being done, or the older one with Pal's eyes. */
export const CURSORS = ['shifter', 'pal'] as const
export const useCursor = () => useChoice('urpal-cursor', CURSORS)
/** What it's doing, in a few words beside that cursor (Tag.cs). */
export const useCursorWords = () => usePref('urpal-cursor-words')
/** What it has done, on a slip of paper that is torn off at the end (Receipt.cs). */
export const useReceipt = () => usePref('urpal-receipt')
