'use client'

import { ArrowUp, Ellipsis, Flag, Mic, Zap } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { getReady } from '@/lib/jarvis/backend'
import { postToLauncher, useCursor } from '@/lib/jarvis/launcher'
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type UIEvent } from 'react'
import { loadPrefs, prefValue, setPrefValue } from '@/lib/jarvis/prefs'
import { KoiPond, POND_SIZE } from '@/lib/jarvis/koi-pond'
import { library, type Quota } from '@/lib/jarvis/library'
import { quotaLeft, quotaTitle } from '@/lib/jarvis/quota'
import type { JarvisMessage } from '@/lib/jarvis/contract'
import { cn } from '@/lib/utils'
import { ApprovalBubble } from './approval-bubble'
import { useVoiceKey } from '@/lib/jarvis/approval-keys'
import { FastReport, openReport } from './report-problem'
import { PalEyes, type Mood } from './pal-eyes'
import { PondCard } from './pond-card'
import { PondView } from './pond-view'
import { VoiceIntro } from './voice-intro'

/** The user said OK on the sharing card (FastConsent) once: it isn't shown again. */
export const FAST_OK = 'urpal-fast-ok'
export const FAST_LOOK = 'urpal-fast-look'
export type FastLook = 'citrus' | 'sunset' | 'tangerine' | 'peach'
export const FAST_LOOKS: { id: FastLook; name: string; swatch: string }[] = [
  { id: 'sunset', name: 'Sunset', swatch: 'linear-gradient(90deg,#ff7a30,#ff5478)' },
  { id: 'citrus', name: 'Citrus pop', swatch: '#ff8c00' },
  { id: 'tangerine', name: 'Tangerine dusk', swatch: 'linear-gradient(90deg,#ff8c00,#ff5e62)' },
  { id: 'peach', name: 'Peach pop', swatch: 'linear-gradient(90deg,#ff9628,#ff708c)' },
]
const LOOK_IDS = new Set<string>(FAST_LOOKS.map(look => look.id))

/** How long a finished task's reply can still be read by pointing at the orb (its bubble goes away much sooner). */
const REPLY_HOLD_MS = 5 * 60_000
/** How long Pal's eyes show how the task went. */
const REPLY_FRESH_MS = 9000

/** The chosen look (the dots behind the three dots); Sunset until another is picked. */
export function useFastLook(): [FastLook, (look: FastLook) => void] {
  const [look, setLook] = useState<FastLook>('sunset')
  useEffect(() => {
    const update = () => {
      const saved = prefValue(FAST_LOOK)
      setLook(saved && LOOK_IDS.has(saved) ? saved as FastLook : 'sunset')
    }
    update()
    void loadPrefs()
    window.addEventListener('urpal-prefs', update)
    return () => window.removeEventListener('urpal-prefs', update)
  }, [])
  return [look, (next: FastLook) => setPrefValue(FAST_LOOK, next)]
}

/** What is shared, once before the first task: Cancel, or OK, start. */
export function FastConsent({ look, onCancel, onContinue }: { look: FastLook; onCancel: () => void; onContinue: () => void }) {
  const move = { initial: { opacity: 0, scale: 0.94 }, animate: { opacity: 1, scale: 1 }, exit: { opacity: 0, scale: 0.94 }, transition: { duration: 0.22 } }
  return (
    <PondCard look={look} role="dialog" aria-label="Before you start" {...move} className="w-full max-w-[400px]">
      <p className="pond-card-title">Before you start</p>
      <p className="mt-2 text-[14px] leading-snug font-medium">
        While a task runs, Google&apos;s Gemini sees the window urPal works in, and for some requests your other open windows too. With a free key, Google may use that to improve its products. Risky steps still ask you first.
      </p>
      <div className="mt-4 flex gap-2">
        <button type="button" onClick={onCancel} className="pond-card-second">Cancel</button>
        <button type="button" onClick={onContinue} className="pond-card-first">OK, start</button>
      </div>
      <p className="mt-3 text-[12px] leading-snug font-medium">Cancel only stops the setup. urPal stays on your PC: click its eyes any time to start again.</p>
    </PondCard>
  )
}

/** Bolts zipping sideways across the island: Fast urPal starting. Citrus pop has one bolt swaying instead. */
function Bolts({ look }: { look: FastLook }) {
  if (look === 'citrus') {
    return <Zap aria-hidden="true" className="fast-bolt-sway absolute top-1/2 left-1/2 -mt-2.5 -ml-2.5 size-5 fill-current opacity-30" />
  }
  return (
    <>
      {[0, 0.4, 0.8].map(delay => (
        <Zap key={delay} aria-hidden="true" className="fast-bolt absolute top-1/2 left-0 -mt-2.5 size-5 fill-current opacity-40"
          style={{ animationDelay: `${delay}s` }} />
      ))}
    </>
  )
}

type FastIslandProps = {
  look: FastLook
  /** Just switched on: the bolts show for a moment, then the orb. */
  loading: boolean
  status: 'idle' | 'working' | 'done' | 'error'
  activity: string
  stopping: boolean
  messages: JarvisMessage[]
  onSend: (prompt: string) => void
  /** The mic: voice mode on. It listens, task after task, until it's turned off (the voice shortcut or the button). */
  onVoice: () => void
  /** Voice mode: what was heard and said last (the subtitles), and whether that task was done; null when it's off. */
  voice: { heard: string; said: string; done?: boolean; speaking?: boolean } | null
  /** How many agents work side by side right now. */
  agents?: number
  onStop: () => void
  onDecide: (id: string, decision: 'run' | 'cancel' | 'trust') => Promise<void>
  /** Gemini requests left today, shown behind the three dots. */
  quota: Quota | null
  /** Report a problem is open (undefined: closed; null: the last task's log). It opens inside the orb. */
  reportTask: string | null | undefined
  onReportClose: () => void
  /** The voice introduction is up under the island, which stays open for it; this puts it off. */
  onSkipVoice?: () => void
}

/** Today's Gemini quota as a small ring and percentage, in the orb's own ink. Red when it's nearly used up. */
function FastQuota({ quota }: { quota: Quota }) {
  const left = quotaLeft(quota)
  const ring = 2 * Math.PI * 7
  const low = left <= 10
  return (
    <span title={quotaTitle(quota)} aria-label={`${left}% of today's Gemini quota left`} role="img"
      className={cn('flex shrink-0 items-center gap-1.5 text-[14px] font-bold tabular-nums', low ? 'text-[#9b1c1c]' : 'text-[var(--fast-soft)]')}>
      <svg viewBox="0 0 18 18" className="size-[20px] -rotate-90" aria-hidden="true">
        <circle cx="9" cy="9" r="7" fill="none" stroke="currentColor" strokeOpacity="0.25" strokeWidth="2.5" />
        <circle cx="9" cy="9" r="7" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"
          strokeDasharray={ring} strokeDashoffset={ring * (1 - left / 100)} className="transition-[stroke-dashoffset] duration-700" />
      </svg>
      {left}% left
    </span>
  )
}

/** How long the orb waits after the pointer leaves before it starts shrinking back. */
const LEAVE_MS = 450
const ROOMY_AT = 24  // letters typed before the orb widens
const ROOMY_WIDTH = 470  // px: the orb while a long request is typed
const WIDEN_MS = 520  // the orb's width transition (OPEN), and a little more
const BOX_LINE = 21  // px: one line of the ask box
const BOX_LINES = 5  // lines the ask box grows to before it scrolls
const BOX_PAD = 27  // px: the box's padding above and below
const ORB = 48
const ASKED_MOST = 160  // letters of a typed request shown while it's worked on
const WARM_MS = 1500  // after the island is up, its pond is made ready for the first click
const STAY_MS = 1900  // the box stays open after voice is turned off, so the koi can be seen coming home
const SENT_MS = 3500  // and after a request is sent, also with the pointer somewhere else
const VOICE_STATUS = /^\s*(Listening|Starting voice mode|Voice mode|Mic is muted)/i
const OPEN = 'width .5s cubic-bezier(.3,1.35,.5,1), height .45s cubic-bezier(.3,1.25,.5,1), border-radius .5s'
const CLOSE = 'width .9s cubic-bezier(.4,0,.2,1), height .6s cubic-bezier(.4,0,.2,1), border-radius .5s'
const DRAIN = 'width .5s .24s cubic-bezier(.3,1.35,.5,1), height .45s .24s cubic-bezier(.3,1.25,.5,1), border-radius .5s .24s'  // the water goes first

/** Right under the island while two agents work: the one place that shows the choice. The same can be said or typed. */
function AgentsPill() {
  const [one, setOne] = useState(false)
  const [busy, setBusy] = useState(false)
  async function choose(count: 1 | 2) {
    setBusy(true)
    try {
      await library('set_agents', { count })
      setOne(count === 1)
    } catch { /* not saved: the pill goes on saying how it is */ }
    setBusy(false)
  }
  return (
    // A dialog, so the window's shape takes it in (Launcher.cs); never modal and never focused.
    <dialog open aria-label="Agents" className="fast-ask fast-agents" onPointerDown={event => event.stopPropagation()}>
      <div className="flex items-center gap-3">
        <p className="text-[13.5px] font-semibold whitespace-nowrap" aria-live="polite">{one ? 'One agent from next time' : 'Two agents'}</p>
        <button type="button" disabled={busy} onClick={() => void choose(one ? 2 : 1)}
          className="rounded-full bg-black/[0.08] px-3 py-1.5 text-[12.5px] font-bold whitespace-nowrap hover:bg-black/[0.14] disabled:opacity-45">{one ? 'Undo' : 'Always use one'}</button>
      </div>
      {one && <p className="mt-0.5 text-[11.5px] font-medium text-black/55">Say “use two agents” any time to go back.</p>}
    </dialog>
  )
}

/** Where something is on the island, from its middle and its top: where the koi starts, or a new look spreads from. */
function spot(thing: HTMLElement, island: HTMLElement) {
  const own = thing.getBoundingClientRect(), all = island.getBoundingClientRect()
  return { x: own.left + own.width / 2 - all.left - all.width / 2, y: own.top + own.height / 2 - all.top, ball: own.width / 2 }
}

/** The same once the island has stopped moving. row: what lies across it. */
function restingSpot(thing: HTMLElement, row: HTMLElement, island: HTMLElement): [number, number] {
  let x = thing.offsetWidth / 2 - row.offsetWidth / 2, y = thing.offsetHeight / 2
  for (let at: HTMLElement | null = thing; at && at !== island; at = at.offsetParent as HTMLElement | null) { x += at.offsetLeft; y += at.offsetTop }
  return [x, y]
}

/** The small orange orb of Fast urPal: Pal's eyes inside a ring of two spinning sparks. Hovering opens it into the
 *  prompt box, one line with the mic; it shrinks back slowly. The mic (or a request) turns it into the koi pond
 *  (koi-pond.ts, pond-view.tsx). What urPal says is typed into a small white bubble at the bottom (Buddy.cs) and
 *  goes away by itself: each update, and the answer, which can be read again by pointing at the orb. A question has the
 *  same look, with buttons, and stays until it's answered. While a task runs the orb's ring spins fast. */
export function FastIsland({ look, loading, status, activity, stopping, messages, onSend, onVoice, voice, agents = 0, onStop, onDecide, quota, reportTask, onReportClose, onSkipVoice }: FastIslandProps) {
  const [draft, setDraft] = useState('')
  const [reply, setReply] = useState<JarvisMessage | null>(null)
  // More: the whole reply (or error) opens right here in the orb, scrolling if it's long; it stays until Less.
  const [expanded, setExpanded] = useState(false)
  useEffect(() => setExpanded(false), [reply])
  const [hover, setHover] = useState(false)
  const [height, setHeight] = useState(ORB)
  const lastStatus = useRef(status)
  const leaving = useRef<number | undefined>(undefined)
  const content = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  const glass = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const row = useRef<HTMLDivElement>(null)
  const water = useRef<HTMLCanvasElement>(null)
  const fish = useRef<HTMLCanvasElement>(null)
  const pond = useRef<KoiPond | null>(null)
  const pen = useRef<CanvasRenderingContext2D | null>(null)  // only to measure words with
  const stayUntil = useRef(0)  // the box stays open until then, wherever the pointer is
  const wasVoice = useRef(false)
  // The three dots: one more row with the quota, the looks and Report.
  const [more, setMore] = useState(false)
  // A long request wraps onto more lines and the orb grows with it (up to BOX_LINES, then the box scrolls): one line
  // that ran on past the edge hid the start of what was typed.
  function fitBox() {
    const field = box.current
    if (!field) return
    // Measured at auto height, then put back and moved to the new height, so a new line slides open (the CSS
    // transition on .fast-input) instead of jumping.
    const was = field.style.height
    field.style.height = 'auto'
    const want = `${Math.min(field.scrollHeight, BOX_LINES * BOX_LINE + BOX_PAD)}px`
    field.style.height = was || want
    void field.offsetHeight
    field.style.height = want
  }
  const longDraft = draft.length > ROOMY_AT || draft.includes('\n')
  useLayoutEffect(fitBox, [draft])
  // The orb widening (or narrowing) re-wraps the words: measure again once it has finished moving.
  useEffect(() => {
    const later = window.setTimeout(fitBox, WIDEN_MS)
    return () => window.clearTimeout(later)
  }, [longDraft])
  const pending = messages.find(message => message.approval && !message.approval.decision)
  const voiceKey = useVoiceKey()
  // While a task runs, pointing at the orb shows the seconds and Stop.
  const [began, setBegan] = useState(0)
  const [, tick] = useState(0)
  const [fresh, setFresh] = useState(false)
  useEffect(() => {
    if (status !== 'working') return
    setBegan(Date.now())
    const clock = window.setInterval(() => tick(n => n + 1), 1000)
    return () => window.clearInterval(clock)
  }, [status])

  // urPal's cursor by the spot it works on, in the look's own colours: the one that turns into what's being done, or the older one.
  const [cursor] = useCursor()
  useEffect(() => postToLauncher(`buddy style fast ${look} ${cursor}`), [look, cursor])

  // When a task ends its reply comes up in the bubble (use-jarvis.ts), and here above the prompt box once pointed at.
  useEffect(() => {
    const was = lastStatus.current
    lastStatus.current = status
    if (was !== 'working' || (status !== 'done' && status !== 'error')) return
    // Voice mode's own status ("Listening…") is not an answer: it showed as the reply once voice was turned off.
    const last = [...messages].reverse().find(message => message.role !== 'user' && !VOICE_STATUS.test(message.text ?? ''))
    if (last) setReply(last)
  }, [status, messages])
  useEffect(() => {
    setFresh(!!reply)
    const timer = window.setTimeout(() => setFresh(false), REPLY_FRESH_MS)
    return () => window.clearTimeout(timer)
  }, [reply])
  // A question takes the bubble's place.
  useEffect(() => { if (pending) postToLauncher('buddy hush') }, [pending])

  // The reply goes after a while, then the orb shrinks back. Its own effect: the messages changing later (the answer
  // being saved) must not cancel the timer. It waits while the pointer is on the orb or a new task is being typed.
  useEffect(() => {
    if (!reply || hover || draft || expanded) return
    const timer = window.setTimeout(() => setReply(null), REPLY_HOLD_MS)
    return () => window.clearTimeout(timer)
  }, [reply, hover, draft, expanded])

  useEffect(() => {
    const box = content.current
    if (!box) return
    const watch = new ResizeObserver(() => setHeight(Math.round(box.offsetHeight) + 5))
    watch.observe(box)
    return () => watch.disconnect()
  }, [])
  useEffect(() => () => window.clearTimeout(leaving.current), [])

  // Where the koi starts, and where a new look spreads from: the button pressed, noted before the page changes.
  const startsAt = useRef<ReturnType<typeof spot> | null>(null)
  const pickedAt = useRef<[number, number] | null>(null)

  /** One of the look dots: kept on this PC. */
  function pickLook(next: FastLook, dot: HTMLElement) {
    const { x, y } = spot(dot, glass.current!)
    pickedAt.current = [x, y]
    setPrefValue(FAST_LOOK, next)
  }

  function startVoice() {
    startsAt.current = spot(button.current!, glass.current!)
    setReply(null)
    onVoice()
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = draft.trim()
    if (!text || status === 'working') return
    startsAt.current = spot(button.current!, glass.current!)
    stayUntil.current = Date.now() + SENT_MS
    setReply(null)
    setDraft('')
    onSend(text)  // the pointer may still be on the orb: it stays open (step and Stop) until the pointer leaves
  }

  const working = status === 'working'
  const lastAsked = [...messages].reverse().find(message => message.role === 'user')?.text.slice(0, ASKED_MOST) ?? ''
  // Voice mode: listening between tasks, or acting on one (the step shows instead of "Say something").
  const listening = !activity || /^(Listening|Starting voice mode)/.test(activity)
  const mood: Mood = pending ? 'wide' : voice?.done && voice.said ? 'happy' : voice && listening ? 'rest' : working ? 'look-l' : reply && fresh ? (reply.role === 'error' ? 'sad' : 'happy') : 'rest'
  // Pointed at, or in use. Closed, it must be the prompt box with Pal's eyes on top: with the answer still in it, the small
  // orb showed the answer's empty corner and no eyes.
  const asked = hover || draft.length > 0 || expanded
  const view = loading ? 'loading' : reportTask !== undefined ? 'report' : voice ? 'voice' : working ? 'working' : reply && asked ? 'reply' : 'idle'
  const wide = view === 'report'
  // A long request gets a wider orb (it grows sideways first, then down), so the words aren't squeezed into a
  // narrow column; it eases back when the box is empty again.
  const roomy = !wide && longDraft
  const boxWidth = wide ? 380 : roomy ? ROOMY_WIDTH : 330
  if (wasVoice.current && !voice) stayUntil.current = Date.now() + STAY_MS
  wasVoice.current = !!voice
  const staying = Date.now() < stayUntil.current
  useEffect(() => {
    if (!staying) return
    const timer = window.setTimeout(() => tick(n => n + 1), stayUntil.current - Date.now() + 20)
    return () => window.clearTimeout(timer)
  })
  const open = view === 'loading' || wide || view === 'voice' || asked || staying || !!onSkipVoice
  useEffect(() => { if (!open) box.current?.blur() }, [open])
  useEffect(() => { if (!open || working || draft) setMore(false) }, [open, working, draft])

  // The koi pond. Nothing of it runs, and nothing is drawn, while there's none.
  const isPond = open && (view === 'voice' || view === 'working')
  const [swims, setSwims] = useState(false)  // the koi is out: there's no button
  const was = useRef({ pond: false, open: false, seen: false })
  const drains = was.current.pond && !isPond && open
  useLayoutEffect(() => {
    const made = pond.current = new KoiPond(water.current!, fish.current!, glass.current!, look)
    const timer = window.setTimeout(() => made.warm(), WARM_MS)
    return () => { window.clearTimeout(timer); made.destroy(); pond.current = null }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- made once; a new look is painted below
  }, [])
  useLayoutEffect(() => {
    const before = was.current
    if (isPond && !before.pond) {
      // Seen again after the small orb: the pond was there all along.
      pond.current?.open(startsAt.current ?? (before.open ? spot(button.current!, glass.current!) : null), !before.seen)
      setSwims(true)
    } else if (!isPond && before.pond) {
      if (open) pond.current?.close(() => restingSpot(button.current!, content.current!, glass.current!), () => setSwims(false))
      else { pond.current?.hide(); setSwims(false) }
    }
    startsAt.current = null
    was.current = { pond: isPond, open, seen: working && (before.seen || isPond) }
  }, [isPond, open, working])
  // The open box is the same water, shallow: two small koi swim round the line you type in.
  useLayoutEffect(() => {
    if (!open || isPond) return
    if (view === 'loading') return pond.current?.hide()
    const line = row.current
    pond.current?.box(line ? { top: restingSpot(line, content.current!, glass.current!)[1] - line.offsetHeight / 2, height: line.offsetHeight } : null)
  }, [open, isPond, view, height, boxWidth])
  useEffect(() => { if (!open) pond.current?.hide() }, [open])
  /** Every letter makes a ring where it lands. */
  function ripple(field: HTMLTextAreaElement) {
    pen.current ??= document.createElement('canvas').getContext('2d')
    if (!pen.current) return
    pen.current.font = getComputedStyle(field).font
    const line = field.value.slice(0, field.selectionEnd).split('\n').pop()!, wide = pen.current.measureText(line).width
    const [x, y] = restingSpot(field, content.current!, glass.current!)
    pond.current?.letter(x - field.offsetWidth / 2 + wide % Math.max(1, field.offsetWidth), y + field.offsetHeight / 2 - BOX_PAD / 2 - 10)
  }
  useLayoutEffect(() => {
    const at = pickedAt.current, island = glass.current!
    pickedAt.current = null
    // On an island bigger than the pond's picture the colours change at once.
    pond.current?.paint(look, at && island.clientHeight < 195 && island.clientWidth < 480 ? at : null)
  }, [look])
  // While urPal works, its own pond isn't in the pictures it takes of the screen: moving water looked like a page that
  // still changes, and it hid what's under it (Launcher.cs).
  useEffect(() => {
    postToLauncher(`pictures ${working ? 'without' : 'with'} island`)
    return () => postToLauncher('pictures with island')
  }, [working])
  const ring = pending ? 'still' : view === 'voice' ? (listening ? 'voice' : 'fast') : working ? 'fast' : 'slow'
  // The orb never scrolls: a box getting the cursor while the orb is still growing (the report's text box) would
  // otherwise scroll its content up, out of sight.
  const unscroll = (event: UIEvent<HTMLDivElement>) => { event.currentTarget.scrollTop = 0; event.currentTarget.scrollLeft = 0 }

  return (<>
    <div className="fast-orb" data-open={open} data-ring={ring} data-pond={isPond}
      style={{ width: !open ? ORB : isPond ? POND_SIZE.width : boxWidth, height: !open ? ORB : isPond ? POND_SIZE.height : height,
        transition: !open ? CLOSE : drains ? DRAIN : OPEN }}
      onPointerEnter={() => { window.clearTimeout(leaving.current); setHover(true) }}
      onPointerLeave={() => { leaving.current = window.setTimeout(() => setHover(false), LEAVE_MS) }}
      onClick={() => { if (!open) setHover(true) }} onScroll={unscroll}>
      <div ref={glass} className={cn('fast-glass relative h-full overflow-hidden', `fast-look-${look}`)} onScroll={unscroll} onPointerMove={() => pond.current?.wake()}>
        <canvas ref={water} className="pond-canvas" aria-hidden="true" />
        <div ref={content} className="relative z-[2]" inert={isPond} style={{ width: boxWidth - 5, transition: 'width .5s cubic-bezier(.3,1.35,.5,1)' }}>
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.div key={view === 'loading' || view === 'report' ? view : 'idle'} initial={{ opacity: 0, filter: 'blur(6px)' }} animate={{ opacity: 1, filter: 'blur(0px)' }}
              exit={{ opacity: 0, filter: 'blur(6px)' }} transition={{ duration: 0.2 }}>
              {view === 'loading' ? (
                <div className="relative grid h-[43px] place-items-center overflow-hidden" role="status">
                  <Bolts look={look} />
                  <span className="relative text-[13px] font-semibold">Starting Fast urPal…</span>
                </div>
              ) : view === 'report' ? (
                <FastReport task={reportTask ?? null} onClose={onReportClose} />
              ) : (<>
                {view === 'reply' && (
                  <div data-dry className={cn('flex gap-2.5 pt-3 pr-2 pb-0.5 pl-[52px]', expanded ? 'items-start' : 'items-center')}>
                    <p className={cn('min-w-0 flex-1 text-[13.5px] leading-snug font-medium',
                      expanded ? 'max-h-[260px] overflow-y-auto pr-1 whitespace-pre-wrap select-text' : 'line-clamp-3')} aria-live="polite">{reply!.text}</p>
                    <button type="button" onClick={() => setExpanded(!expanded)} aria-expanded={expanded}
                      className="fast-button shrink-0 rounded-full px-3 py-1.5 text-[12px] font-bold">{expanded ? 'Less' : 'More'}</button>
                  </div>
                )}
                {/* One line: Pal's eyes (below), what you type, the three dots, and the mic or send. Only the words grow downwards. */}
                <form onSubmit={submit}>
                  <div ref={row} className="flex min-h-[48px] items-start pr-[4.5px] pl-[52px]">
                    <textarea ref={box} rows={1} value={draft} onChange={event => { setDraft(event.target.value); ripple(event.target); if (!working && event.target.value.trim()) getReady() }} placeholder="Ask urPal…" aria-label="Ask urPal"
                      maxLength={4000} tabIndex={open ? 0 : -1} data-dry
                      onKeyDown={event => {
                        // Enter sends, as the one-line box did; Shift+Enter starts a new line.
                        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                          event.preventDefault()
                          event.currentTarget.form?.requestSubmit()
                        }
                      }}
                      className="fast-reveal fast-input block min-w-0 flex-1 resize-none overflow-y-auto bg-transparent py-[13.5px] text-[15px] leading-[21px] font-medium outline-none" />
                    <button type="button" onClick={() => setMore(!more)} tabIndex={open ? 0 : -1} aria-expanded={more} aria-label="More" title="More" data-dry
                      className="fast-reveal mt-[9px] mr-[7px] ml-1 grid size-[30px] shrink-0 place-items-center rounded-full hover:bg-[var(--fast-veil)]">
                      <Ellipsis aria-hidden="true" className="size-[21px]" strokeWidth={3} />
                    </button>
                    {/* Nothing typed: the mic turns voice mode on (so does the voice shortcut, useVoiceKey). */}
                    <button ref={button} type={draft.trim() ? 'submit' : 'button'} onClick={draft.trim() ? undefined : startVoice} tabIndex={open ? 0 : -1} data-swims={swims}
                      aria-label={draft.trim() ? 'Send' : 'Voice mode'}
                      title={draft.trim() ? 'Send' : `Voice mode${voiceKey ? `, ${voiceKey}` : ''} (your voice goes to Gemini with your own key, only while it's on)`}
                      className="fast-reveal fast-button fast-mic mt-[4.5px] grid size-[39px] shrink-0 place-items-center rounded-full">
                      <Mic aria-hidden="true" className="size-[19px]" strokeWidth={2.6} data-on={!draft.trim()} />
                      <ArrowUp aria-hidden="true" className="size-[19px]" strokeWidth={2.6} data-on={!!draft.trim()} />
                    </button>
                  </div>
                  <AnimatePresence mode="popLayout" initial={false}>
                    {more && open && (
                      <motion.div key="more" data-dry initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.2 }}
                        className="flex h-[42px] items-center justify-between pr-4 pb-1.5 pl-4">
                        {quota ? <FastQuota quota={quota} /> : <span />}
                        <span role="radiogroup" aria-label="Look" className="flex gap-px">
                          {FAST_LOOKS.map(option => (
                            <button key={option.id} type="button" role="radio" aria-checked={option.id === look} aria-label={option.name} title={option.name}
                              onClick={event => pickLook(option.id, event.currentTarget)} className="fast-dot"><i style={{ background: option.swatch }} /></button>
                          ))}
                        </span>
                        <button type="button" onClick={() => openReport()} title="Report a problem"
                          className="flex h-[30px] items-center gap-1.5 rounded-full bg-[var(--fast-veil)] px-2.5 text-[14px] font-semibold hover:brightness-90">
                          <Flag aria-hidden="true" className="size-[15px]" strokeWidth={2.6} />Report
                        </button>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </form>
              </>)}
            </motion.div>
          </AnimatePresence>
        </div>
        <canvas ref={fish} className="pond-canvas pond-fish" aria-hidden="true" />
        <AnimatePresence initial={false}>
          {isPond && (
            <motion.div key="pond" className="absolute inset-0 z-[4]" exit={{ opacity: 0 }} transition={{ duration: 0.16 }}>
              <PondView pond={pond} voice={!!voice} heard={voice ? voice.heard : lastAsked} said={voice?.said ?? ''} speaking={!!voice?.speaking} done={!!voice?.done}
                listening={!!voice && listening && !pending} activity={pending ? 'Waiting for your answer' : voice || stopping ? activity : 'Working on it'}
                stopping={stopping} seconds={voice || !began ? 0 : Math.max(0, Math.round((Date.now() - began) / 1000))} voiceKey={voiceKey} onStop={onStop} />
            </motion.div>
          )}
        </AnimatePresence>
        {/* A click on Pal's eyes: the cursor is in the prompt box, ready to type. */}
        {view !== 'loading' && <button type="button" title="Fast urPal" aria-label="Open Fast urPal" onClick={() => box.current?.focus()} className="fast-eyes"><PalEyes mood={mood} color="currentColor" /></button>}
      </div>
    </div>
    {pending && !loading && <ApprovalBubble key={pending.approval!.id} message={pending} onDecide={onDecide} />}
    {onSkipVoice && !pending && view !== 'report' && <VoiceIntro mic={button} onSkip={onSkipVoice} />}
    {agents > 1 && !pending && working && !stopping && <AgentsPill />}
  </>)
}

