'use client'

import { Check, MicOff, Square } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import type { KoiPond, PondPhase } from '@/lib/jarvis/koi-pond'

const LETTER_MS = 26    // between two letters landing on the water
const LETTERS_MS = 420  // all new ones are down by then, however many there are
const DONE_MS = 3600    // an answer stays on the water this long (it's in urPal's bubble too), then it's your turn again
const LEFT = 24, TOP = 47  // where the words begin (.pond-line)
const ROOM = 6  // px above and below a line's words, for letters on their way down (.pond-say)
const LINE = 62, LINES = 118  // letters that fit in two big lines, and in three smaller ones
/** How much smaller a request gets when urPal starts on it, for each size of its letters (.pond-say). */
const SHRINK = { big: 0.62, middle: 0.78, small: 0.887 }
const MUTED = /^Mic is muted/

const wordsOf = (text: string) => text.replace(/^[\s,.;:!?]+/, '').split(/\s+/).filter(Boolean)

/** Words that drop onto the water letter by letter. The ones before `from` are already there. */
function Words({ words, from = 0, round = 0 }: { words: string[]; from?: number; round?: number }) {
  const gap = Math.min(LETTER_MS, LETTERS_MS / Math.max(1, words.slice(from).join('').length))
  let landed = 0
  return (
    <>
      {words.map((word, index) => (
        <span key={`${round}-${index}`} className="pond-word">
          {Array.from(word).map((letter, n) => <i key={n} style={index < from ? undefined : { animationDelay: `${Math.round(landed++ * gap)}ms` }}>{letter}</i>)}
          {index < words.length - 1 && ' '}
        </span>
      ))}
    </>
  )
}

/** Where a word stands on the pond once it has landed (its animation doesn't count). */
function boxOf(word: HTMLElement, pond: HTMLElement) {
  let left = 0, top = 0
  for (let at: HTMLElement | null = word; at && at !== pond; at = at.offsetParent as HTMLElement | null) { left += at.offsetLeft; top += at.offsetTop }
  return { left, top, right: left + word.offsetWidth, bottom: top + word.offsetHeight }
}

type PondViewProps = {
  pond: RefObject<KoiPond | null>
  /** Voice mode; otherwise a typed request is being worked on. */
  voice: boolean
  heard: string
  said: string
  /** They began to speak while the last answer was up; no words yet. */
  speaking: boolean
  /** The task was done, as far as urPal could check. */
  done: boolean
  listening: boolean
  activity: string
  stopping: boolean
  /** Seconds a typed request has taken so far. */
  seconds: number
  voiceKey: string
  onStop: () => void
}

/** What's on the water: that it listens, what you say, what urPal does, and how it went. */
export function PondView({ pond, voice, heard: hears, said, speaking, done, listening, activity, stopping, seconds, voiceKey, onStop }: PondViewProps) {
  const muted = MUTED.test(activity)
  const [over, setOver] = useState(false)
  useEffect(() => {
    setOver(false)
    if (!said) return
    const timer = window.setTimeout(() => setOver(true), DONE_MS)
    return () => window.clearTimeout(timer)
  }, [said])
  const phase: PondPhase = muted ? 'wait' : !listening ? 'work' : said ? (over ? 'wait' : 'done') : hears ? 'talk' : 'wait'
  // "Say something" only once it really hears you.
  const hint = muted ? activity : speaking ? 'Listening' : !activity || activity.startsWith('Listening') ? 'Say something' : 'One moment'
  const off = hint !== 'Say something' ? '' : voiceKey ? `${voiceKey} to stop` : 'The button turns it off'

  // What you asked stays in sight for as long as urPal works on it.
  const asked = useRef('')
  if (hears || listening) asked.current = hears
  const heard = asked.current

  // Speech comes in pieces: only the new words drop in, the ones before them stay as they are.
  const words = wordsOf(heard)
  const shown = useRef<{ words: string[]; from: number; round: number }>({ words: [], from: 0, round: 0 })
  const before = shown.current
  if (words.join(' ') !== before.words.join(' ')) {
    let same = 0
    while (same < words.length && words[same] === before.words[same]) same += 1
    // The last word may only have got its full stop: that's no new word. Something else altogether: all of it is new.
    shown.current = { words, from: same === words.length ? Math.min(before.from, same) : same, round: same ? before.round : before.round + 1 }
  }
  const { from, round } = shown.current
  const size = heard.length <= LINE ? 'big' : heard.length <= LINES ? 'middle' : 'small'
  const steps = wordsOf(activity)
  const says = wordsOf(said)

  const layer = useRef<HTMLDivElement>(null)
  const say = useRef<HTMLDivElement>(null)
  const line = useRef<HTMLParagraphElement>(null)
  useLayoutEffect(() => pond.current?.setPhase(phase), [pond, phase])

  // A long request rolls up, so its newest words are always in sight. What urPal does comes right under it.
  useLayoutEffect(() => {
    const box = say.current
    if (!box) return
    box.dataset.long = String((box.firstElementChild as HTMLElement).offsetHeight > box.clientHeight + 2)
    layer.current?.style.setProperty('--step', `${Math.round(TOP + (heard ? (box.offsetHeight - 2 * ROOM) * SHRINK[size] + 5 : 0))}px`)
  }, [heard, phase, size])

  // The water is calm behind the words, and each new one makes rings where it lands.
  useLayoutEffect(() => {
    const water = pond.current, on = layer.current
    if (!water || !on) return
    const talk = phase === 'talk'
    const boxes = Array.from((talk ? say : line).current?.querySelectorAll<HTMLElement>('.pond-word') ?? []).map(word => boxOf(word, on))
    const right = Math.max(phase === 'work' ? LEFT + 215 : 0, ...boxes.map(box => box.right)), bottom = Math.max(TOP + (phase === 'wait' ? line.current?.offsetHeight ?? 0 : 0), ...boxes.map(box => box.bottom))
    water.keepClear(boxes.length ? { left: LEFT, top: TOP, width: right - LEFT, height: bottom - TOP } : null)
    if (phase === 'wait' || !boxes.length) return
    if (!talk) return water.drop(phase === 'work' ? 110 : 90, (boxes[0].top + bottom) / 2)
    const fresh = boxes.slice(from)
    const rings = fresh.length > 3 ? [0, fresh.length >> 1, fresh.length - 1].map(i => fresh[i]) : fresh
    const timers = rings.map((word, i) => window.setTimeout(() => water.drop((word.left + word.right) / 2, (word.top + word.bottom) / 2), i * LETTERS_MS / 3))
    return () => timers.forEach(timer => window.clearTimeout(timer))
  }, [pond, phase, heard, activity, said, from])

  return (
    <div ref={layer} className="pond-layer" data-phase={phase}
      onPointerMove={event => {
        const box = event.currentTarget.getBoundingClientRect(), y = event.clientY - box.top
        if (pond.current) pond.current.pointer = y > 60 ? [event.clientX - box.left, y] : null
      }}
      onPointerLeave={() => { if (pond.current) pond.current.pointer = null }}>
      {/* Letters on their own can't be read out: this can. */}
      <p className="sr-only" aria-live="polite">{phase === 'wait' ? `${hint}. ${off}` : phase === 'talk' ? heard : phase === 'work' ? activity : said}</p>
      <div aria-hidden="true">
        {phase === 'wait' && <p ref={line} key={hint} className="pond-line pond-hint" data-late={hint === 'One moment'} data-now={speaking}><Words words={wordsOf(hint)} />{off && <small>{off}</small>}</p>}
        {(phase === 'talk' || phase === 'work') && heard && (
          <div ref={say} className="pond-line pond-say" data-size={size} data-got={phase === 'work'}><p><Words words={words} from={from} round={round} /></p></div>
        )}
        {phase === 'work' && <p ref={line} key={activity} className="pond-line pond-step" data-size={activity.length > 30 ? 'middle' : 'big'}><Words words={steps} /></p>}
        {phase === 'done' && (done ? (
          <div className="pond-line pond-done">
            <p ref={line}><Words words={['Done']} /><Check className="pond-tick" strokeWidth={3} /></p>
            <small>{said}</small>
          </div>
        ) : <p ref={line} key={said} className="pond-line pond-answer" data-size={said.length <= LINE ? 'big' : 'middle'}><Words words={says} /></p>)}
      </div>
      {!voice && seconds > 0 && <span className="pond-time">{seconds}s</span>}
      <button type="button" onClick={onStop} disabled={stopping} className="pond-stop" aria-label={voice ? 'Turn voice off' : 'Stop'}
        title={!voice ? 'Stop' : voiceKey ? `Turn voice off (${voiceKey})` : 'Turn voice off'}>
        {voice ? <MicOff aria-hidden="true" className="size-[17px]" strokeWidth={2.6} /> : <Square aria-hidden="true" className="size-[14px] fill-current" />}
      </button>
    </div>
  )
}
