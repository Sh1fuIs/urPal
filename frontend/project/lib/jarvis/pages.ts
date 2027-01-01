'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import type { JarvisStatus } from './contract'
import { postToLauncher } from './launcher'
import { loadPrefs, prefValue } from './prefs'

/**
 * urPal has two pages: the island (app/page.tsx) and the main window (app/window). Requests, voice and cards stay with the
 * island; the main window asks for them here and is told how it goes. Nothing is sent while the window isn't on the screen.
 */
export type Now = { agreed: boolean; status: JarvisStatus; activity: string; voice: boolean; waiting: boolean; stopping: boolean; answers: number }
type Said =
  | { type: 'here' }
  | { type: 'seen'; on: boolean }
  | { type: 'ask'; nr: number; prompt: string; undo?: number }
  | { type: 'voice' }
  | { type: 'stop' }
  | { type: 'now'; now: Now }
  | { type: 'took'; nr: number; ok: boolean }
  | { type: 'level'; value: number }

/** 'off': the main window doesn't come along when urPal starts (its icon by the clock still opens it). */
export const WINDOW_TOO = 'urpal-window'
const LEVEL = 'urpal-voice-level'
const ANSWER_MS = 1500

const free = (now: Now) => now.agreed && now.status !== 'working' && !now.voice && !now.waiting

/** The island's end. does.ask: a request typed in the main window, or its Undo (the number of the task it takes back). */
export function useMainWindow(now: Now, settled: boolean, does: { ask: (prompt: string, undo?: number) => void; voice: () => void; stop: () => void }) {
  const last = useRef(now), act = useRef(does), seen = useRef(false), line = useRef<BroadcastChannel | null>(null)
  last.current = now
  act.current = does
  useEffect(() => {
    const open = line.current = new BroadcastChannel('urpal')
    const tell = (said: Said) => open.postMessage(said)
    open.onmessage = ({ data }: MessageEvent<Said>) => {
      if (data.type === 'seen') {
        seen.current = data.on
        if (data.on) tell({ type: 'now', now: last.current })
      } else if (data.type === 'ask') {
        const ok = free(last.current)
        tell({ type: 'took', nr: data.nr, ok })
        if (ok) act.current.ask(data.prompt, data.undo)
      } else if (data.type === 'voice') act.current.voice()
      else if (data.type === 'stop') act.current.stop()
    }
    tell({ type: 'here' })  // started again while the window is open: it says so, and is told how things are
    const level = (event: Event) => { if (seen.current) tell({ type: 'level', value: (event as CustomEvent).detail }) }
    window.addEventListener(LEVEL, level)
    return () => { window.removeEventListener(LEVEL, level); open.close() }
  }, [])
  const { agreed, status, activity, voice, waiting, stopping, answers } = now
  useEffect(() => { if (seen.current) line.current?.postMessage({ type: 'now', now: last.current } satisfies Said) },
    [agreed, status, activity, voice, waiting, stopping, answers])
  // What is shared comes first: only then may the window be opened, and it comes along at the start.
  useEffect(() => {
    if (agreed && settled) void loadPrefs().then(() => postToLauncher(prefValue(WINDOW_TOO) === 'off' ? 'window allowed' : 'window start'))
  }, [agreed, settled])
}

/** The main window's end. ask: true once the island has taken the request; then the window makes room for the work. */
export function useIsland() {
  const [now, setNow] = useState<Now | null>(null)
  const line = useRef<BroadcastChannel | null>(null)
  const asked = useRef(new Map<number, (ok: boolean) => void>())
  useEffect(() => {
    const open = line.current = new BroadcastChannel('urpal')
    const look = () => open.postMessage({ type: 'seen', on: document.visibilityState === 'visible' } satisfies Said)
    open.onmessage = ({ data }: MessageEvent<Said>) => {
      if (data.type === 'now') setNow(data.now)
      else if (data.type === 'here') look()
      else if (data.type === 'took') asked.current.get(data.nr)?.(data.ok)
      else if (data.type === 'level') window.dispatchEvent(new CustomEvent(LEVEL, { detail: data.value }))
    }
    look()
    document.addEventListener('visibilitychange', look)
    return () => { document.removeEventListener('visibilitychange', look); open.postMessage({ type: 'seen', on: false } satisfies Said); open.close() }
  }, [])
  const nr = useRef(0)
  const ask = useCallback(async (prompt: string, undo?: number) => {
    const mine = nr.current += 1
    const took = await new Promise<boolean>(done => {
      asked.current.set(mine, done)
      window.setTimeout(() => done(false), ANSWER_MS)
      line.current?.postMessage({ type: 'ask', nr: mine, prompt, undo } satisfies Said)
    })
    asked.current.delete(mine)
    if (took) postToLauncher('window away')
    return took
  }, [])
  const voice = useCallback(() => line.current?.postMessage({ type: 'voice' } satisfies Said), [])
  const stop = useCallback(() => line.current?.postMessage({ type: 'stop' } satisfies Said), [])
  return { now, free: !!now && free(now), ask, voice, stop }
}
export type Island = ReturnType<typeof useIsland>

/** How loud it is at the microphone, up to 10 times a second while voice mode is on; only for what draws it. */
export function useLevel(onLevel: (value: number) => void) {
  const told = useRef(onLevel)
  told.current = onLevel
  useEffect(() => {
    const level = (event: Event) => told.current((event as CustomEvent).detail)
    window.addEventListener(LEVEL, level)
    return () => window.removeEventListener(LEVEL, level)
  }, [])
}

/** What urPal's window (MainWindow.cs) tells its page: "voice:Ctrl+Alt+M", "recordings:on". */
export function useFromLauncher(onTold: (what: string, value: string) => void) {
  const told = useRef(onTold)
  told.current = onTold
  useEffect(() => {
    const got = (event: Event) => {
      const [what, ...value] = String((event as CustomEvent).detail || '').split(':')
      told.current(what, value.join(':'))
    }
    window.addEventListener('urpal-window', got)
    return () => window.removeEventListener('urpal-window', got)
  }, [])
}
