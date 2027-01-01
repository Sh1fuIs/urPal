'use client'

import { library } from './library'

/**
 * The island's own choices (Quiet island, Move aside, where it's pinned...), kept by urPal's backend so they survive
 * restarts and updates. The page's browser storage alone forgot them: it belongs to the backend's address, and the
 * backend gets a new port every time urPal starts. Browser storage is still kept as a quick first guess.
 */
let saved: Record<string, string> | null = null
let loading: Promise<void> | null = null
// The island and the main window are two pages: what's chosen in one holds in the other at once.
let others: BroadcastChannel | null = null

function otherPage() {
  if (!others) {
    others = new BroadcastChannel('urpal-prefs')
    others.onmessage = () => { loading = null; void loadPrefs() }
  }
  return others
}

const changed = () => window.dispatchEvent(new Event('urpal-prefs'))

export function loadPrefs() {
  otherPage()
  loading ??= library<{ prefs: Record<string, string> }>('prefs').then(({ prefs }) => {
    // Choices this page still has that the backend never got (from before they were kept there) move over once.
    const moved: Record<string, string> = {}
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        const value = key && localStorage.getItem(key)
        if (key && /^urpal-[a-z-]{1,24}$/.test(key) && value && /^[a-z0-9.]{1,10}$/.test(value) && !(key in prefs)) moved[key] = value
      }
    } catch { /* no browser storage */ }
    saved = { ...prefs, ...moved }
    if (Object.keys(moved).length) void library('set_prefs', { prefs: moved }).catch(() => {})
    changed()
  }).catch(() => { loading = null })
  return loading
}

export function prefValue(key: string): string | null {
  if (saved) return saved[key] ?? null
  try { return localStorage.getItem(key) } catch { return null }
}

export function setPrefValue(key: string, value: string | null) {
  saved = { ...(saved ?? {}) }
  if (value) saved[key] = value
  else delete saved[key]
  try { if (value) localStorage.setItem(key, value); else localStorage.removeItem(key) } catch { /* kept by the backend */ }
  void library('set_prefs', { prefs: { [key]: value ?? '' } }).then(() => otherPage().postMessage(key)).catch(() => {})
  changed()
}
