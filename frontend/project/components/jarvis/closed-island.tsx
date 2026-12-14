import { Download, Send } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState, type ReactNode } from 'react'
import type { JarvisStatus, TaskStep } from '@/lib/jarvis/contract'
import type { UpdateInfo } from '@/lib/jarvis/library'
import { lookFor, THINKING } from '@/lib/jarvis/steps'
import { AnimatedGreeting } from './animated-greeting'
import { GlanceView, glanceColor, type GlanceItem } from './glance'
import { PAL, PalEyes, type Mood } from './pal-eyes'
import { Wordmark } from './wordmark'
import { cn } from '@/lib/utils'

export type ClosedState = {
  phase: 'boot' | 'greeting' | 'complete'
  status: JarvisStatus
  activity: string
  needsYou: boolean
  steps: TaskStep[]
  startedAt: number
  finishedAt: number
  /** Gemini answered "busy" and urPal is retrying or switching model. */
  busy: boolean
  /** The task ended with a problem. */
  failed: boolean
  glance: GlanceItem | null
  update: UpdateInfo | null
  sleepy: boolean
  /** Moved aside to the left edge: only Pal's eyes show, and task news pops out beside them for a moment. */
  compact?: boolean
  /** Quiet island: weather, battery and quota only while the pointer is over it. Task news always shows. */
  quiet?: boolean
  hovered?: boolean
  /** Quitting: Pal says goodbye before urPal closes. */
  farewell?: boolean
}

function elapsed(from: number, to: number) {
  const total = Math.max(0, Math.round((to - from) / 1000))
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

/** The closed island: Pal's eyes on the left, and whatever is new beside them. */
export function ClosedIsland(state: ClosedState) {
  const [now, setNow] = useState(() => Date.now())
  const ticking = state.status === 'working'
  useEffect(() => {
    if (!ticking) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [ticking])

  let mood: Mood = state.sleepy ? 'sleepy' : 'rest'
  let color = PAL.accent
  let key = 'rest'
  let content: ReactNode = null
  let right: ReactNode = null
  let bar = false
  const timer = state.startedAt ? elapsed(state.startedAt, state.status === 'working' ? now : state.finishedAt || now) : ''

  if (state.farewell) {
    mood = 'happy'; key = 'bye'
    content = <span className="font-bold"><AnimatedGreeting text="See you soon" /></span>
  } else if (state.phase === 'greeting') {
    mood = 'happy'; key = 'hi'
    content = <span className="font-bold">Hi, I&apos;m <Wordmark /></span>
  } else if (state.phase === 'boot') {
    key = 'boot'
  } else if (state.needsYou) {
    mood = 'wide'; color = PAL.amber; key = 'needs'
    content = <span className="font-bold" style={{ color: PAL.amber }}>Needs you · tap to review</span>
    right = <Send className="size-4" style={{ color: PAL.amber }} strokeWidth={2.5} />
  } else if (state.status === 'working') {
    const current = state.steps[state.steps.length - 1]
    const look = lookFor(current)
    bar = true
    if (state.busy) {
      mood = 'dizzy'; color = PAL.amber; key = 'busy'
      content = <span className="font-bold">Gemini is busy</span>
      right = <span className="text-[13px] font-semibold text-white/55">switching…</span>
    } else if (look === THINKING) {
      mood = 'think'; key = 'think'
      content = <span className="font-bold">Thinking…</span>
      right = <span className="text-[13px] font-semibold text-white/55 tabular-nums">{timer}</span>
    } else {
      const Icon = look.icon
      mood = 'look-l'; key = `step-${state.steps.length}`
      content = (
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="grid size-[22px] shrink-0 place-items-center rounded-[7px]" style={{ background: look.color }}>
            <Icon className="size-3.5 text-black/80" strokeWidth={2.6} />
          </span>
          <span className="max-w-64 truncate font-bold">{state.activity || look.label(current?.target ?? '')}</span>
        </span>
      )
      right = <span className="text-[13px] font-semibold text-white/55 tabular-nums">{timer}</span>
    }
  } else if (state.status === 'done' && state.startedAt) {
    if (state.failed) {
      mood = 'sad'; color = PAL.red; key = 'failed'
      content = <span className="max-w-72 truncate font-bold" style={{ color: PAL.red }}>{state.activity || 'Something went wrong'}</span>
      right = <span className="text-[13px] font-semibold text-white/55">Tap</span>
    } else {
      mood = 'happy'; color = PAL.mint; key = 'done'
      content = <span className="max-w-72 truncate font-bold" style={{ color: PAL.mint }}>{state.activity || 'Done'}</span>
      right = <span className="text-[13px] font-semibold text-white/55 tabular-nums">{timer}</span>
    }
  } else if (state.status === 'error') {
    mood = 'sad'; color = PAL.red; key = 'error'
    content = <span className="max-w-72 truncate font-bold" style={{ color: PAL.red }}>{state.activity && state.activity !== 'Listening' ? state.activity : 'Something went wrong'}</span>
    right = <span className="text-[13px] font-semibold text-white/55">Tap</span>
  } else if (state.update?.newer && state.update.latest && !state.sleepy) {
    mood = 'star'; color = PAL.gold; key = 'update'
    content = <span className="font-bold"><Wordmark /> {state.update.latest} is ready</span>
    right = <Download className="size-4" style={{ color: PAL.gold }} strokeWidth={2.5} />
  } else if (state.glance && !state.sleepy && (!state.quiet || state.hovered)) {
    mood = 'look-r'; color = glanceColor(state.glance); key = `glance-${state.glance.kind}`
    content = <GlanceView item={state.glance} />
  }

  // On the left edge the island is just Pal's eyes. Task news (a new step, done, needs you) pops out beside them
  // and tucks back in; idle extras like the weather stay hidden there.
  const news = !(key === 'rest' || key === 'boot' || key === 'hi' || key === 'bye' || key === 'update' || key.startsWith('glance'))
  const [peek, setPeek] = useState('')
  useEffect(() => {
    if (!state.compact || !news) { setPeek(''); return }
    setPeek(key)
    if (key === 'needs') return
    const timer = window.setTimeout(() => setPeek(''), key === 'done' ? 4000 : 2600)
    return () => window.clearTimeout(timer)
  }, [state.compact, news, key])
  if (state.compact && peek !== key) content = null

  return (
    <span className={cn('relative flex h-11 items-center gap-4 text-[15px]', state.compact && !content ? 'px-[15px]' : 'px-[18px]')}>
      <PalEyes mood={mood} color={color} />
      <AnimatePresence mode="popLayout" initial={false}>
        {content && (
          <motion.span
            key={key}
            initial={{ opacity: 0, x: -6, filter: 'blur(4px)' }}
            animate={{ opacity: 1, x: 0, filter: 'blur(0px)' }}
            exit={{ opacity: 0, x: 6, filter: 'blur(4px)' }}
            transition={{ duration: 0.25 }}
            className="flex min-w-0 items-center gap-3 whitespace-nowrap"
          >
            {content}
            {right && <span className="flex shrink-0 items-center">{right}</span>}
          </motion.span>
        )}
      </AnimatePresence>
      {bar && (
        <span className="absolute inset-x-[18px] bottom-[5px] h-[2px] overflow-hidden rounded-full bg-white/10" aria-hidden="true">
          <span className="block h-full w-2/5 animate-[pal-shimmer_1.6s_ease-in-out_infinite] rounded-full bg-linear-to-r from-[#a5adff] to-[#6ee7a8]" />
        </span>
      )}
    </span>
  )
}
