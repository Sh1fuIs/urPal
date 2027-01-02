'use client'

import { Check, Mic, MicOff, Square } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AGENTS, Fish, FISH_OPEN, FISH_SIZE } from '@/lib/jarvis/fish'
import type { PondLook } from '@/lib/jarvis/koi-pond'

const DONE_MS = 2600   // "Done" is up this long: the answer itself is in urPal's bubble (Buddy.cs)
const HINT_MS = 6000   // what to do, as voice mode comes on; then the koi and the mic say enough
const MUTED = /^Mic is muted/

type FishViewProps = {
  look: PondLook
  /** How many work side by side: each has its koi. */
  agents: number
  /** Voice mode; otherwise a typed request is being worked on. */
  voice: boolean
  heard: string
  said: string
  /** They began to speak while the last answer was up; no words yet. */
  speaking: boolean
  /** The task was done, as far as urPal could check. */
  done: boolean
  listening: boolean
  /** How voice mode is going ("Listening"), and what urPal does right now ("Clicking Save"). */
  activity: string
  step: string
  /** A question is up, right under it. */
  asking: boolean
  stopping: boolean
  /** Seconds a typed request has taken so far. */
  seconds: number
  /** The pointer is on it: what it does, for how long, and Stop. */
  pointed: boolean
  voiceKey: string
  onStop: () => void
  onSize: (size: { width: number; height: number }) => void
}

/** The island while urPal listens or works: a koi going round in the dark (fish.ts), and beside it what you say, or what it does
 *  once you point at it. Nothing else: what it does is at its cursor, and what it has to say in its bubble (Buddy.cs). */
export function FishView({ look, agents, voice, heard, said, speaking, done, listening, activity, step, asking, stopping, seconds, pointed, voiceKey, onStop, onSize }: FishViewProps) {
  const ready = !activity || activity.startsWith('Listening'), muted = MUTED.test(activity), idle = voice && listening && !asking
  const [over, setOver] = useState(false)
  useEffect(() => {
    setOver(false)
    if (!said) return
    const timer = window.setTimeout(() => setOver(true), DONE_MS)
    return () => window.clearTimeout(timer)
  }, [said])
  const [known, setKnown] = useState(false)  // what to do in voice mode
  useEffect(() => {
    if (!idle || !ready) return
    const timer = window.setTimeout(() => setKnown(true), heard ? 0 : HINT_MS)
    return () => window.clearTimeout(timer)
  }, [idle, ready, heard])

  // Also while a task runs: 16 of 44 things said in one real session began then, and only the koi was there. Pointing at it shows the step.
  const talks = voice && !!heard && !said && !muted && !asking && !stopping && (idle || !pointed)
  const hint = !idle || talks ? '' : muted ? 'Mic is muted' : said && done && !over ? 'Done' : speaking ? 'Listening' : !ready ? 'One moment' : !known ? 'Say something' : pointed ? 'Listening' : ''
  const doing = asking ? 'Waiting for your answer' : stopping ? 'Stopping' : agents > 1 ? 'Two jobs at once' : step || 'Working on it'
  const text = talks ? heard : idle ? hint : pointed ? doing : ''
  const keys = idle && voiceKey && (hint === 'Say something' || pointed) ? `${voiceKey} to stop` : ''

  const water = useRef<HTMLCanvasElement>(null)
  const fish = useRef<Fish | null>(null)
  const line = useRef<HTMLDivElement>(null)
  const words = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    const made = fish.current = new Fish(water.current!)
    const stepped = (event: Event) => made.step((event as CustomEvent<number>).detail)
    window.addEventListener('urpal-did', stepped)
    return () => { window.removeEventListener('urpal-did', stepped); made.destroy(); fish.current = null }
  }, [])
  const beside = !!text || pointed
  useLayoutEffect(() => fish.current?.set(look, agents, { beside: beside || idle, tall: beside, slow: asking }), [look, agents, beside, idle, asking])
  useLayoutEffect(() => onSize(beside ? { width: Math.ceil(line.current!.offsetWidth) + 2, height: FISH_OPEN.height } : FISH_SIZE))
  // The newest words are always in sight.
  useLayoutEffect(() => {
    const own = words.current
    if (!own || !talks) return
    const back = getComputedStyle(own).direction === 'rtl'
    own.scrollLeft = back ? -own.scrollWidth : own.scrollWidth
    own.dataset.long = own.scrollWidth <= own.clientWidth + 2 ? '' : back ? 'right' : 'left'
  }, [talks, heard])

  return (<>
    <canvas ref={water} aria-hidden="true" />
    <p className="sr-only" aria-live="polite">{talks ? heard : idle ? said || [hint || 'Listening', keys].filter(Boolean).join('. ') : doing}</p>
    {idle && !beside && <Mic aria-hidden="true" className="fish-mic" strokeWidth={2.4} />}
    {beside && (
      <div ref={line} className="fish-line">
        {talks ? (
          <span ref={words} key="heard" dir="auto" className="fish-heard" aria-hidden="true">
            {heard.split(/\s+/).filter(Boolean).map((word, at) => <span key={`${at} ${word}`}>{word} </span>)}
          </span>
        ) : text && <span key={idle ? text : 'step'} className="fish-step" aria-hidden="true">{text}{hint === 'Done' && <Check className="fish-tick" style={{ color: AGENTS[look][0] }} strokeWidth={3} />}</span>}
        {keys && <small>{keys}</small>}
        {!voice && pointed && seconds > 0 && <time>{`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`}</time>}
        {pointed && (
          <button type="button" onClick={onStop} disabled={stopping} title={!voice ? 'Stop' : voiceKey ? `Turn voice off (${voiceKey})` : 'Turn voice off'}>
            {voice ? <><MicOff aria-hidden="true" strokeWidth={2.6} />Voice off</> : <><Square aria-hidden="true" className="fill-current" />Stop</>}
          </button>
        )}
      </div>
    )}
  </>)
}
