'use client'

import { useCallback, useEffect, useState } from 'react'
import { useUpdateNow } from '@/lib/jarvis/update-now'
import { postToLauncher } from '@/lib/jarvis/launcher'
import { library, type Contact, type Quota, type UpdateInfo } from '@/lib/jarvis/library'
import { useFromLauncher, useIsland, type Now } from '@/lib/jarvis/pages'

export type Phone = { id: string; name: string; online: boolean }
export type Remote = { available: boolean; phones: Phone[]; screenshots: boolean; pairing: boolean }
export type Info = {
  quota: Quota
  connections: {
    keys: Record<'main' | 'backup', { set: boolean; ends: string }>
    apps: { id: string; ok: boolean; version?: string; old?: boolean; updating?: boolean }[]
    contacts: Contact[]
    memories: { id: number; note: string }[]
    settings: { updates: boolean; folder: string; agents: 1 | 2 }
    remote: Remote
  }
}
/** A finished task (past_tasks.py). undo: "now", urPal puts it back itself; "ask", it does so in the app, with its cards; "": it can't be undone. */
export type Done = { id: number; request: string; answer: string; did: string; when: number; undo: 'now' | 'ask' | ''; undone: boolean; again: boolean }

/** What more than one page of the main window needs, kept while you go from one to the next. */
export function useShared() {
  const island = useIsland(), updater = useUpdateNow()
  const [info, setInfo] = useState<Info | null>(null)
  const [update, setUpdate] = useState<UpdateInfo | null>(null)
  const [keys, setKeys] = useState<string | null>(null), [film, setFilm] = useState(false)
  const [draft, setDraft] = useState('')
  const [seen, setSeen] = useState(0)  // how often the window came into view: what it shows is read again each time
  useEffect(() => {
    const look = () => { if (document.visibilityState === 'visible') setSeen(times => times + 1) }
    document.addEventListener('visibilitychange', look)
    return () => document.removeEventListener('visibilitychange', look)
  }, [])
  const reload = useCallback(() => library<Info>('info').then(setInfo).catch(() => {}), [])
  const answers = island.now?.answers
  useEffect(() => { void reload() }, [reload, seen, answers])
  useEffect(() => { library<UpdateInfo>('update_check').then(setUpdate).catch(() => {}) }, [seen])
  useFromLauncher((what, value) => {
    if (what === 'voice' && !/^(taken|letter|no)$/.test(value)) setKeys(value)
    else if (what === 'recordings') setFilm(value === 'on')
  })
  useEffect(() => { postToLauncher('keys approval voice'); postToLauncher('recordings ?') }, [seen])
  return { island, updater, info, reload, update, setUpdate, keys: keys ?? 'Ctrl+Alt+M', film, draft, setDraft, seen, answers }
}
export type Shared = ReturnType<typeof useShared>

export const spaced = (keys: string) => keys.replaceAll('+', ' + ')

/** How urPal is now, in a word or two, what to do about it, and how its eyes look. */
export function stateOf(now: Now | null, keys: string): { word: string; note: string; mood: 'rest' | 'happy' | 'shut' | 'wide'; calm: boolean } {
  if (!now) return { word: 'Starting', note: 'One moment.', mood: 'shut', calm: true }
  if (!now.agreed) return { word: 'Not set up yet', note: 'Click its eyes at the top of your screen to begin.', mood: 'rest', calm: true }
  if (now.waiting) return { word: 'Waiting for you', note: 'There’s a card for you to answer.', mood: 'wide', calm: false }
  if (now.stopping) return { word: 'Stopping', note: 'One moment.', mood: 'shut', calm: false }
  if (now.status === 'working') return { word: 'Working on it', note: now.activity || 'You can go on with your own things.', mood: 'happy', calm: false }
  if (now.voice) return { word: 'Listening', note: 'Say what you want done.', mood: 'wide', calm: false }
  return { word: 'Ready', note: keys ? `Press ${spaced(keys)} and talk, or type here.` : 'Type here what you want done, or press the microphone.', mood: 'rest', calm: true }
}

/** Why a request wasn't taken. */
export const notNow = (now: Now | null) => !now ? 'urPal is still starting. Try again in a moment.'
  : !now.agreed ? 'urPal isn’t set up yet. Click its eyes at the top of your screen first.'
    : now.waiting ? 'urPal is waiting for your answer on a card. Answer that first.'
      : now.voice ? 'Listening is on. Just say it, or turn that off first.'
        : now.status === 'working' ? 'urPal is still on something else. Try again when it’s done, or press Stop.' : 'urPal didn’t answer. Try again in a moment.'
