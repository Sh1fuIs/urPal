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

