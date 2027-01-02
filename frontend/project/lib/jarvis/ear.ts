'use client'

import { useCallback, useEffect, useState } from 'react'
import { library } from './library'
import { prefValue } from './prefs'
import { WAKE } from './wake'

/** Cohere Transcribe, urPal's own listener (backend/ear_files.py). knows: whether it knows the user's language. */
export type EarNow = { there: boolean; on: boolean; knows: boolean; size: number; got: number; message: string; state: '' | 'getting' | 'starting' | 'ready' | 'stuck' | 'failed' }

/** The recommendation was seen: the window doesn't come to the front for it again. */
export const EAR_SHOWN = 'urpal-ear-shown'
/** And answered: it's on the Voice page from then on. */
export const EAR_ASKED = 'urpal-ear-asked'
export const earWanted = (ear: EarNow | null) => !!ear?.knows && !ear.there

/** What's new was seen (window/news.tsx): it's shown once, and the window comes to the front for it once. */
export const NEWS_SEEN = 'urpal-pal-seen'
/** Nothing new for somebody whose language Cohere doesn't know, or who has "Hey Pal" on already. */
export const newsDue = (ear: EarNow) => ear.knows && prefValue(WAKE) !== 'on' && prefValue(NEWS_SEEN) !== 'on'
export const mb = (bytes: number) => Math.round(bytes / 1e6)
export const progress = (ear: EarNow) => ear.state === 'starting' ? 'Starting it' : `${mb(ear.got)} of ${mb(ear.size)} MB · ${Math.floor(100 * ear.got / ear.size)}%`

export function useEar(seen: number) {
  const [ear, setEar] = useState<EarNow | null>(null)
  const ask = useCallback((action: string, fields = {}) => void library<EarNow>(action, fields).then(setEar).catch(() => {}), [])
  const busy = ear?.state === 'getting' || ear?.state === 'starting'
  useEffect(() => { ask('ear') }, [ask, seen])
  useEffect(() => {
    if (!busy) return
    const timer = window.setInterval(() => ask('ear'), 300)
    return () => window.clearInterval(timer)
  }, [busy, ask])
  return { ear, busy, part: ear ? 100 * ear.got / ear.size : 0, get: () => ask('ear_get'), stop: () => ask('ear_stop'), choose: (on: boolean) => ask('set_ear', { on }) }
}
export type Ear = ReturnType<typeof useEar>
