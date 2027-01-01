'use client'

import { useEffect, useRef, type RefObject } from 'react'
import { dive, warmDive } from './dive'
import { FISH_OPEN } from './fish'
import { freePlace, type Place } from './free-place'
import type { PondLook } from './koi-pond'

const TOUCH_MS = 1200  // you moved the pointer on it: it doesn't run away from under it
const WARM_MS = 5000   // after the start, when nothing else is going on
const HOME_MS = 900    // after a task it swims back to the middle of the top
const REMEMBER = 5     // spots urPal pointed at lately: it doesn't come up on those either

/** Fast urPal's island dives away when urPal clicks something under it (Launcher.cs says so, and has let the click through by
 *  then: nothing waits for this). Only for urPal's own clicks: from your pointer it never runs, or Stop couldn't be reached. */
export function useDive(mover: RefObject<HTMLDivElement | null>, state: { on: boolean; look: PondLook; working: boolean; asking: boolean }) {
  const now = useRef(state)
  now.current = state
  const at = useRef<Place>([0, 0])
  const spots = useRef<Place[]>([])
  const moving = useRef(false)
  const homing = useRef(0)
  const touched = useRef({ when: 0, x: -1, y: -1 })

  const held = () => {
    const island = mover.current
    return !island || moving.current || !now.current.on || now.current.asking || Date.now() - touched.current.when < TOUCH_MS
  }
  async function go(to: Place) {
    moving.current = true
    const from = at.current
    at.current = to
    await dive(mover.current!, from, to, now.current.look)
    moving.current = false
    if (!now.current.working) homeSoon()
  }
  function homeSoon() {
    window.clearTimeout(homing.current)
    if (!at.current[0] && !at.current[1]) return
    homing.current = window.setTimeout(() => {
      const island = mover.current
      if (now.current.working || !island) return
      if (held() || island.matches(':hover') || island.contains(document.activeElement)) homeSoon()
      else void go([0, 0])
    }, HOME_MS)
  }
  /** Out of the way of the newest spot; again when the next one came where it was going. */
  async function clear() {
    for (let i = 0; i < 3 && !held(); i++) {
      const box = mover.current!.getBoundingClientRect(), least = now.current.working ? FISH_OPEN : { width: 0, height: 0 }
      const to = freePlace({ width: Math.max(box.width, least.width), height: Math.max(box.height, least.height) },
        { width: window.innerWidth, height: window.innerHeight }, spots.current, at.current)
      if (!to) return
      await go(to)
    }
  }

  useEffect(() => {
    const note = (event: Event) => {
      const { x, y } = (event as CustomEvent<{ x: number; y: number }>).detail, sharp = window.devicePixelRatio || 1
      spots.current = [[x / sharp, y / sharp] as Place, ...spots.current].slice(0, REMEMBER)
    }
    const inTheWay = (event: Event) => { note(event); void clear() }
    const island = mover.current
    // The pointer itself moved, not only what's under it, nor urPal putting it back where it was.
    const touch = (event: PointerEvent) => {
      const last = touched.current
      if (event.screenX !== last.x || event.screenY !== last.y) touched.current = { when: Date.now(), x: event.screenX, y: event.screenY }
    }
    window.addEventListener('urpal-in-the-way', inTheWay)
    window.addEventListener('urpal-pointed', note)
    island?.addEventListener('pointermove', touch)
    return () => {
      window.removeEventListener('urpal-in-the-way', inTheWay)
      window.removeEventListener('urpal-pointed', note)
      island?.removeEventListener('pointermove', touch)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- everything it uses is in refs
  }, [mover])

  useEffect(() => {
    if (!state.on) return
    const timer = window.setTimeout(() => warmDive(now.current.look), WARM_MS)
    return () => window.clearTimeout(timer)
  }, [state.on])
  // Nothing to do any more: back home, unless you're using it where it is.
  useEffect(() => {
    if (!state.working) homeSoon()
    return () => window.clearTimeout(homing.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- everything else it uses is in refs
  }, [state.working, mover])
}
