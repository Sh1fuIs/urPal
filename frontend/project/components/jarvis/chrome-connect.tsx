'use client'

import { ArrowUpRight, Check, Loader2 } from 'lucide-react'
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode, type RefObject } from 'react'
import type { PondLook } from '@/lib/jarvis/koi-pond'
import { library } from '@/lib/jarvis/library'
import { PondCard } from './pond-card'

/** The urPal version the Connect Chrome card was last skipped on: it comes back once after the next update. */
export const CHROME_ASKED = 'urpal-chrome-asked'

/** 'on' once Chrome was connected. The extension first reports up to 30 s after urPal starts, so its silence before that means nothing then. */
export const CHROME_OK = 'urpal-chrome-ok'

/** Whether to show Connect Chrome now: not while Chrome is connected, and not again on a version it was skipped on. */
export function chromeAskDue(get: (key: string) => string | null, version: string, connected: boolean) {
  if (connected) return false
  return get(CHROME_ASKED) !== (version || 'yes')
}

/** old: Chrome runs a copy of the extension from another folder, too old for the agents, that a reload doesn't update. updating: that isn't known yet. */
type ChromeState = { ok: boolean; version: string; old: boolean; updating: boolean }
const NO_CHROME: ChromeState = { ok: false, version: '', old: false, updating: false }

/** Is an extension the agents can use talking to urPal now? (library.py connections.) */
export async function chromeConnected(): Promise<ChromeState> {
  const info = await library<{ connections: { apps: ({ id: string } & Partial<ChromeState>)[] } }>('info')
  const chrome = info.connections.apps.find(app => app.id === 'chrome')
  const old = Boolean(chrome?.old), updating = Boolean(chrome?.updating)
  return { ok: Boolean(chrome?.ok) && !old && !updating, version: chrome?.version || '', old, updating }
}

const wait = (ms: number) => new Promise(done => window.setTimeout(done, ms))

/** Looks whether Chrome is connected, once per start: ok() when it is, ask() when the card should come up. A Chrome that was connected before
 *  (known) gets the time its extension takes to report, and is asked about only when it turns out to run an old copy. */
export async function lookForChrome(known: boolean, ok: () => void, ask: () => void) {
  for (let left = known ? 14 : 0, busy = 10; ;) {
    const chrome = await chromeConnected().catch(() => NO_CHROME)
    if (chrome.ok) return ok()
    if (chrome.updating && busy-- > 0) { await wait(500); continue }
    if (chrome.old || !known) return ask()
    if (left-- <= 0) return
    await wait(3000)
  }
}

const LINES = [
  'Opens each agent\'s window, puts it in place and groups its tabs in orange or pink.',
  'Tells urPal the moment a page has loaded, so there\'s no fixed wait.',
  'Asks you right next to the button when an agent needs your OK.',
  'Clears its tabs, colours and windows away when the task ends.',
  'Talks only to urPal on this PC. Setup takes about a minute, once.',
]

function Title({ children }: { children: string }) {
  return <p className="pond-card-title">{children}</p>
}

function Num({ n }: { n: number }) {
  return <span className="grid size-[22px] shrink-0 place-items-center rounded-full bg-[var(--card-ink)] text-[12px] font-extrabold text-[var(--card-on)]">{n}</span>
}

/** A bit of text to paste in Chrome, with a Copy button. */
function CopyChip({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch { /* the text is still there to select */ }
  }
  return (
    <span className="flex h-[34px] items-center justify-between gap-2 rounded-[12px] bg-[var(--card-veil)] pr-1.5 pl-3">
      <code className="min-w-0 flex-1 truncate font-mono text-[12.5px] select-all" title={text}>{text}</code>
      <button type="button" onClick={copy} className="h-6 shrink-0 rounded-full bg-[var(--card-ink)] px-2.5 text-[12px] font-bold text-[var(--card-on)] hover:opacity-85">
        {copied ? 'Copied' : 'Copy'}
      </button>
    </span>
  )
}

/** Lets the card be dragged anywhere on the screen by its background, never by its buttons or the text to copy. frame: what moves, the
 *  island's own, so the window's shape goes along. It stays whole on the screen, and is back at its place the next time. */
function useMovable(frame: RefObject<HTMLElement | null>) {
  const from = useRef<{ x: number; y: number; id: number } | null>(null)
  const at = useRef({ x: 0, y: 0 })
  useEffect(() => {
    const element = frame.current
    if (!element) return
    const place = (x: number, y: number) => {
      const box = element.getBoundingClientRect()
      const left = box.left - at.current.x, top = box.top - at.current.y
      at.current = { x: Math.max(-left, Math.min(x, window.innerWidth - left - box.width)), y: Math.max(-top, Math.min(y, window.innerHeight - top - box.height)) }
      element.style.transform = at.current.x || at.current.y ? `translate(${at.current.x}px, ${at.current.y}px)` : ''
    }
    const move = (event: PointerEvent) => {
      if (from.current?.id === event.pointerId) place(event.clientX - from.current.x, event.clientY - from.current.y)
    }
    const drop = (event: PointerEvent) => {
      if (from.current?.id !== event.pointerId) return
      from.current = null
      document.documentElement.removeAttribute('data-urpal-moving')
    }
    const fit = () => place(at.current.x, at.current.y) // a taller step near the bottom edge: back onto the screen
    const sizes = new ResizeObserver(fit)
    sizes.observe(element)
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', drop)
    window.addEventListener('pointercancel', drop)
    window.addEventListener('resize', fit)
    return () => {
      sizes.disconnect()
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', drop)
      window.removeEventListener('pointercancel', drop)
      window.removeEventListener('resize', fit)
      document.documentElement.removeAttribute('data-urpal-moving')
      element.style.transform = ''
    }
  }, [frame])
  return (event: ReactPointerEvent<HTMLElement>) => {
    if (event.button !== 0 || (event.target as Element).closest('button, a, code')) return
    event.preventDefault()
    from.current = { x: event.clientX - at.current.x, y: event.clientY - at.current.y, id: event.pointerId }
    event.currentTarget.setPointerCapture(event.pointerId) // a quick flick past the card's edge still drags it
    document.documentElement.setAttribute('data-urpal-moving', '') // the window's shape follows every frame
  }
}

/** After the Fast urPal card (only in the Fast urPal app): Connect Chrome, in the same style. Skip, or the steps with a
 *  live check that turns to Connected by itself. When the extension was there all along and only now reports, the card goes away by itself. */
export function ChromeConnect({ look, onSkip, onDone, frame }: { look: PondLook; onSkip: () => void; onDone: () => void; frame: RefObject<HTMLElement | null> }) {
  const grab = useMovable(frame)
  const [step, setStep] = useState<'ask' | 'setup'>('ask')
  const [where, setWhere] = useState<{ folder: string; store: string } | null>(null)
  const [error, setError] = useState('')
  const [chrome, setChrome] = useState<ChromeState>(NO_CHROME)
  const done = useRef(onDone)
  done.current = onDone
  const wasThere = step === 'ask' && chrome.ok
  useEffect(() => { if (wasThere) done.current() }, [wasThere])

  useEffect(() => {
    if (step !== 'setup') return
    library<{ ok: boolean; folder?: string; store?: string; error?: string }>('connect_chrome')
      .then(got => got.ok ? setWhere({ folder: got.folder || '', store: got.store || '' }) : setError(got.error || 'The extension folder is missing.'))
      .catch(() => setError('urPal didn\'t answer. Try again in a moment.'))
  }, [step])

  useEffect(() => {
    // The live check: urPal's own backend, on this PC. Nothing here touches a task's speed.
    let live = true
    const look = () => chromeConnected().then(got => { if (live) setChrome(got) }).catch(() => {})
    void look()
    const timer = window.setInterval(look, 1500)
    return () => { live = false; window.clearInterval(timer) }
  }, [])

  const shell = (children: ReactNode, label: string) => (
    <PondCard look={look} role="dialog" aria-label={label} initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.94 }} transition={{ duration: 0.22 }} className="w-full max-w-[460px] cursor-grab touch-none select-none active:cursor-grabbing" onPointerDown={grab}>
      <span aria-hidden="true" title="Drag to move" className="absolute -top-[60px] left-1/2 h-1 w-9 -translate-x-1/2 rounded-full bg-[var(--card-ink)] opacity-35" />
      {children}
    </PondCard>
  )

  if (step === 'ask') return shell(<>
    <Title>{chrome.old ? 'Update urPal in Chrome' : 'Connect Chrome'}</Title>
    <p className="mt-2 text-[14px] leading-snug font-medium">{chrome.old
      ? `Chrome still has an older urPal extension (${chrome.version}), so urPal's agents can't use it. Add the new one: it takes the old one's place.`
      : 'urPal\'s agents work faster and tidier in Chrome with the urPal extension.'}</p>
    <ul className="mt-3 flex flex-col gap-1.5 text-[13.5px] leading-snug font-medium">
      {LINES.map(line => <li key={line} className="flex gap-2"><Check aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" strokeWidth={3} />{line}</li>)}
    </ul>
    <div className="mt-5 flex gap-2">
      <button type="button" onClick={onSkip} className="pond-card-second">Skip</button>
      <button type="button" onClick={() => setStep('setup')} className="pond-card-first">Connect Chrome</button>
    </div>
    <p className="mt-3 text-center text-[12px] font-medium">Skip keeps urPal working the way it does today.</p>
  </>, 'Connect Chrome')

  if (chrome.ok) return shell(<>
    <Title>Set up Chrome</Title>
    <div className="mt-4 flex items-start gap-3 rounded-2xl bg-[var(--card-veil)] p-3">
      <span className="grid size-7 shrink-0 place-items-center rounded-full bg-[var(--card-ink)] text-[var(--card-on)]"><Check aria-hidden="true" className="size-4" /></span>
      <span>
        <span className="block text-[14px] font-semibold">Chrome is connected</span>
        <span className="block text-[12.5px] font-medium">urPal for Chrome{chrome.version ? ` ${chrome.version}` : ''} is talking to urPal.</span>
      </span>
    </div>
    <ul className="mt-3 flex flex-col gap-1.5 text-[13.5px] leading-snug font-medium">
      {['Two-agent tasks now open in Chrome through the extension.',
        'If Chrome is closed or the extension is off, urPal works the way it does today.'].map(line => (
        <li key={line} className="flex gap-2"><Check aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" strokeWidth={3} />{line}</li>
      ))}
    </ul>
    <div className="mt-5 flex"><button type="button" onClick={onDone} className="pond-card-first">Done</button></div>
  </>, 'Chrome is connected')

  return shell(<>
    <Title>Set up Chrome</Title>
    {where?.store && (
      <div className="mt-4 flex flex-col gap-2">
        <span className="flex items-center gap-2 text-[13px] font-semibold"><Num n={1} />Add urPal for Chrome</span>
        <button type="button" onClick={() => void library('open_chrome_store').catch(() => {})}
          className="pond-card-first flex items-center justify-center gap-1.5">
          Open in Chrome Web Store<ArrowUpRight aria-hidden="true" className="size-4" />
        </button>
      </div>
    )}
    <div className="mt-4 flex flex-col gap-2">
      <span className="flex items-center gap-2 text-[13px] font-semibold">
        <Num n={where?.store ? 2 : 1} />{where?.store ? 'Or add it from urPal\'s folder' : 'Add it from urPal\'s folder'}
      </span>
      <span className="text-[12.5px] leading-snug font-medium">Open this page in Chrome, turn on Developer mode, press Load unpacked and paste the folder.{chrome.old && ' It takes the old one\'s place.'}</span>
      <CopyChip text="chrome://extensions" />
      {where ? <CopyChip text={where.folder} /> : error ? <span className="text-[12.5px] font-bold">{error}</span> : null}
    </div>
    <div className="mt-4 flex items-center gap-3 rounded-2xl bg-[var(--card-veil)] p-3" role="status">
      <Loader2 aria-hidden="true" className="size-5 shrink-0 animate-spin motion-reduce:animate-none" />
      <span>
        <span className="block text-[13.5px] font-semibold">Waiting for Chrome…</span>
        <span className="block text-[12px] font-medium">This turns to Connected by itself.</span>
      </span>
    </div>
    <div className="mt-5 flex gap-2">
      <button type="button" onClick={() => setStep('ask')} className="pond-card-second">Back</button>
      <button type="button" onClick={onSkip} className="pond-card-second">Skip for now</button>
    </div>
  </>, 'Set up Chrome')
}
