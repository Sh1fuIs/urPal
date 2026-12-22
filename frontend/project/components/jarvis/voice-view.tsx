'use client'

import { Check, MicOff } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { PalEyes } from './pal-eyes'

const SIDE = 20         // sound bars on each side of the middle one
const BEAT_MS = 100     // the microphone's own pace: a piece of sound every 100 ms
const LOUDEST = 4       // the highest level the backend sends (mic.py, height)
const WORD_MS = 38      // between two new words coming up
const WORDS_MS = 380    // all new words are up by then, however many there are
const GOT_MS = 450      // no new words for this long while urPal works: they're understood

/** The bars and the light at the bottom of the island. They're the real microphone: flat means it hears nothing. While urPal
 *  works a calm wave runs through them. Drawn straight onto the page, without redrawing the island. */
function VoiceWave({ busy }: { busy: boolean }) {
  const bars = useRef<HTMLDivElement>(null)
  const glow = useRef<HTMLSpanElement>(null)
  const working = useRef(busy)
  working.current = busy
  useEffect(() => {
    const all = Array.from(bars.current?.children ?? []) as HTMLElement[]
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const past = new Array<number>(SIDE + 1).fill(0)
    let level = 0, beat = 0, flat = false
    const heard = (event: Event) => { level = Math.min(1, Math.max(0, Number((event as CustomEvent).detail) / LOUDEST || 0)) }
    const draw = () => {
      past.unshift(level)
      past.pop()
      beat += 1
      const wave = working.current && !calm
      const quiet = !wave && past.every(was => was === 0)
      if (quiet && flat) return  // nothing to hear: nothing to draw
      flat = quiet
      all.forEach((bar, index) => {
        const away = Math.abs(index - SIDE)
        const own = 0.72 + 0.28 * Math.abs(Math.sin(index * 2.4))  // no two bars alike, as in real sound
        const tall = Math.max(past[away] * own * (1 - away / (SIDE * 2.2)), wave ? 0.17 + 0.13 * Math.sin(beat * 0.55 - away * 0.6) : 0)
        bar.style.transform = `scaleY(${(0.1 + 0.9 * tall).toFixed(3)})`
      })
      if (glow.current) glow.current.style.opacity = (0.12 + 0.88 * Math.max((past[0] + past[1] + past[2]) / 3, wave ? 0.2 : 0)).toFixed(2)
    }
    window.addEventListener('urpal-voice-level', heard)
    const timer = window.setInterval(draw, BEAT_MS)
    return () => { window.removeEventListener('urpal-voice-level', heard); window.clearInterval(timer) }
  }, [])
  return (
    <>
      <span ref={glow} className="voice-glow" aria-hidden="true" />
      <div ref={bars} className="voice-wave" aria-hidden="true">{Array.from({ length: 2 * SIDE + 1 }, (_, index) => <i key={index} />)}</div>
    </>
  )
}

/** What was heard, as words that come up one after another. Speech comes in pieces: the new words are bright, the ones before
 *  them a little softer. A long request rolls up, so its newest words are always in sight. */
function HeardWords({ text, listening }: { text: string; listening: boolean }) {
  const words = text.replace(/^[\s,.;:!?]+/, '').split(/\s+/).filter(Boolean)
  const shown = useRef<{ words: string[]; from: number; round: number }>({ words: [], from: 0, round: 0 })
  const before = shown.current
  if (words.join(' ') !== before.words.join(' ')) {
    let same = 0
    while (same < words.length && words[same] === before.words[same]) same += 1
    // The last word may only have got its full stop: that's no new word. Something else altogether: all of it is new.
    shown.current = { words, from: same === words.length ? Math.min(before.from, same) : same, round: same ? before.round : before.round + 1 }
  }
  const { from, round } = shown.current
  const box = useRef<HTMLDivElement>(null)
  const [long, setLong] = useState(false)
  const [settled, setSettled] = useState(false)
  useEffect(() => {
    setSettled(false)
    const timer = window.setTimeout(() => setSettled(true), GOT_MS)
    return () => window.clearTimeout(timer)
  }, [text])
  const got = settled && !listening
  useLayoutEffect(() => {
    const outside = box.current
    const line = outside?.firstElementChild as HTMLElement | null
    if (outside && line) setLong(line.offsetHeight > outside.clientHeight + 2)
  }, [text, got])
  const gap = Math.min(WORD_MS, WORDS_MS / Math.max(1, words.length - from))
  return (
    <div ref={box} className="voice-words" data-long={long} data-got={got}>
      <p>
        {words.map((word, index) => (
          <span key={`${round}-${index}`} className="voice-word" data-old={index < from} style={{ animationDelay: `${Math.max(0, index - from) * gap}ms` }}>
            {word}
            {/* The cursor waits right after the last word for more; once urPal works on them it turns into a tick. */}
            {index < words.length - 1 ? ' '
              : got ? <Check aria-hidden="true" className="voice-tick size-[14px]" strokeWidth={3.6} /> : <span className="voice-caret" aria-hidden="true" />}
          </span>
        ))}
      </p>
    </div>
  )
}

/** The island in voice mode: what urPal does (or that it listens), what you said, and your voice as light and bars. */
export function VoiceView({ heard, said, listening, activity, stopping, voiceKey, onStop }: {
  heard: string
  said: string
  listening: boolean
  activity: string
  stopping: boolean
  voiceKey: string
  onStop: () => void
}) {
  return (
    <div className="relative overflow-hidden">
      <div className="flex h-[45px] items-center gap-2 pr-1 pl-[7px]">
        <span className="grid size-8 shrink-0 place-items-center"><PalEyes mood={listening ? 'rest' : 'look-l'} color="currentColor" /></span>
        <span className={listening ? 'min-w-0 flex-1 truncate text-[13px] font-semibold opacity-85' : 'min-w-0 flex-1 truncate text-[15px] font-semibold'}>
          {listening ? 'Listening' : activity}</span>
        <button type="button" onClick={onStop} disabled={stopping} aria-label="Turn voice off" title={voiceKey ? `Turn voice off (${voiceKey})` : 'Turn voice off'}
          className="fast-button relative z-10 grid size-[39px] shrink-0 place-items-center rounded-full disabled:opacity-50">
          <MicOff aria-hidden="true" className="size-[19px]" strokeWidth={2.6} />
        </button>
      </div>
      <div className="relative z-10 px-4 pt-0.5" aria-live="polite">
        {heard ? <HeardWords text={heard} listening={listening} />
          : listening && (
            <p className="text-[16px] leading-[21px] font-semibold">Say a task{' '}
              <span className="text-[12.5px] font-medium text-[var(--fast-soft)]">{voiceKey ? `${voiceKey} to stop` : 'The button turns it off'}</span></p>
          )}
        {said && <span className="sr-only">{said}</span>}
      </div>
      <VoiceWave busy={!listening} />
    </div>
  )
}
