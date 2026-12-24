'use client'

import { ChevronLeft } from 'lucide-react'
import { AnimatePresence, motion, type Variants } from 'motion/react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent as ReactPointerEvent } from 'react'
import { flushSync } from 'react-dom'
import { MOVE_ASIDE, QUIET, usePin, usePref, useWantedSide, type Side } from '@/lib/jarvis/launcher'
import { IDLE_PHRASE_INTERVAL_MS } from '@/lib/jarvis/idle-phrases'
import { useJarvis } from '@/lib/jarvis/use-jarvis'
import { useDive } from '@/lib/jarvis/use-dive'
import { lookFor, THINKING } from '@/lib/jarvis/steps'
import { cn } from '@/lib/utils'
import { ClosedIsland } from './closed-island'
import { useGlance } from './glance'
import { UpdatePopup, useUpdate } from './update-popup'
import { IslandPanel } from './island-panel'
import { InfoTip } from './info-tip'
import { KeyCheckup } from './key-checkup'
import { AutopilotPage, HistoryPage, QuotaCard, SettingsPage, SettingsParts, useQuota, type SettingsPart } from './library'
import { LibraryGrid, TILES, type TileId } from './library-grid'
import { PAL, PalEyes, type Mood } from './pal-eyes'
import { StopButton } from './stop-button'
import { ReportButton, ReportPanel } from './report-problem'
import { useAway } from '@/lib/jarvis/away'
import { QuitButton, quitUrPal } from './quit-button'
import { TabGlyph } from './tile-icons'
import { Wordmark } from './wordmark'
import { VOICE_PROMPT } from '@/lib/jarvis/backend'
import type { JarvisMessage } from '@/lib/jarvis/contract'
import { FAST_APP, FAST_ASKED, FAST_NO, FAST_OK, FAST_ON, FastConsent, FastIsland, fastIntroDue, ModePill, useFastLook } from './fast-mode'
import { PictureCard } from './picture-card'
import { VOICE_INTRO, voiceIntroDue } from './voice-intro'
import { CHROME_ASKED, CHROME_OK, ChromeConnect, chromeAskDue, lookForChrome } from './chrome-connect'
import { loadPrefs, prefValue, setPrefValue } from '@/lib/jarvis/prefs'

const GREETING_DELAY_MS = 350
const GREETING_DURATION_MS = 2600
const IDLE_CLOSE_DELAY_MS = 10_000
/** After the pointer leaves the open island. */
const LEAVE_CLOSE_DELAY_MS = 2_500
const COMPLETION_HOLD_MS = 3500
/** After this long with nothing happening, Pal's eyes close until you hover. */
const SLEEP_AFTER_MS = 10 * 60_000
/** After a slow task, the check-up suggestion waits this long once the answer shows, so it can be read first. */
/** After Approve, the card shows "Approved" for this long before the island shrinks back while the task goes on. */
const APPROVED_HOLD_MS = 700
/** After Continue on the Fast urPal card, how long the bolts zip across the small island before its prompt box shows. */
const FAST_LOADING_MS = 1400
/** After the Connect Chrome card has gone, before the voice introduction comes up. */
const VOICE_INTRO_DELAY_MS = 700
/** Moving between the top and the left edge: it tucks into the edge it's on, then slides out of the other one. */
const TUCK_MS = 220
const SLIDE_MS = 420

type IntroPhase = 'boot' | 'greeting' | 'complete'
type Tab = 'home' | 'history' | 'library' | 'autopilot' | 'settings'
type Page = Tab | Exclude<TileId, 'history' | 'autopilot' | 'settings'>

const TAB_GROUPS: { id: Tab; title: string }[][] = [
  [{ id: 'home', title: 'Home' }, { id: 'history', title: 'Task history' }, { id: 'library', title: 'Library' }],
  [{ id: 'autopilot', title: 'Autopilot' }, { id: 'settings', title: 'Settings' }],
]

/** iOS-style spring for every change of the island's size: a quick settle with a small bounce. */
const MORPH = { type: 'spring', visualDuration: 0.48, bounce: 0.2 } as const
const FADE = { duration: 0.26, ease: [0.2, 0.8, 0.2, 1] } as const
const PAGE_WIDTH = { home: 660, library: 720, other: 680, sheet: 800 }
/** On the left edge the panel opens like a drawer: full height at once, sliding out to the right (and back in). */
const DRAWER_OPEN = { width: MORPH, height: { duration: 0 } } as const
const DRAWER_CLOSE = { width: { type: 'spring', visualDuration: 0.4, bounce: 0.05 }, height: { duration: 0.18, delay: 0.32 } } as const
/** What shows inside slides in from the left edge instead of growing from the middle. */
const VIEW_LEFT: Variants = {
  hidden: { opacity: 0, x: -48, filter: 'blur(6px)' },
  shown: { opacity: 1, x: 0, filter: 'blur(0px)', transition: { ...FADE, delay: 0.06 } },
  gone: { opacity: 0, x: -48, filter: 'blur(6px)', transition: { duration: 0.16 } },
}
/** Closing after Approve, like closing an app: a slower, softer spring while the page shrinks into the island. */
// The goodbye when quitting: how long "See you soon" shows, then how long the island takes to float away.
const FAREWELL_BYE_MS = 1500
const FAREWELL_AWAY_MS = 700
const APP_CLOSE = { type: 'spring', visualDuration: 0.6, bounce: 0.1 } as const

/** How what's showing comes and goes; `custom` is true for the app-style close after Approve. */
const VIEW: Variants = {
  hidden: { opacity: 0, scale: 0.94, filter: 'blur(8px)' },
  shown: (soft: boolean) => ({ opacity: 1, scale: 1, filter: 'blur(0px)', transition: soft ? { ...FADE, delay: 0.18 } : FADE }),
  gone: (soft: boolean) => soft
    // The page stays visible while it shrinks into the island, and only fades near the end.
    ? { opacity: 0, scale: 0.45, filter: 'blur(10px)', transition: { duration: 0.45, ease: [0.32, 0.72, 0, 1],
        opacity: { duration: 0.3, delay: 0.1, ease: [0.4, 0, 1, 1] }, filter: { duration: 0.35, delay: 0.08 } } }
    : { opacity: 0, scale: 0.94, filter: 'blur(8px)', transition: { duration: 0.16 } },
}

function greeting() {
  const hour = new Date().getHours()
  return hour < 5 ? 'Up late?' : hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
}
const SETTINGS_PAGES: Partial<Record<Page, SettingsPart>> = {
  contacts: 'contacts', memory: 'memory', keys: 'keys', apps: 'apps', island: 'island', updates: 'updates',
}

const NO_MESSAGES: JarvisMessage[] = []
const nothing = () => {}
const notAsked = async () => {}

export function JarvisIsland() {
  const { status, activity, messages, send, clearHistory, decide, stop, stopping, pendingApproval, steps, startedAt, finishedAt, voice, agents, picture, wipePicture } = useJarvis()
  const [page, setPage] = useState<Page>('home')
  // Fast urPal (fast-mode.tsx, backend live_mode.py): the small orange island; its tasks go over Gemini Live.
  const [fastOn, setFastOn] = usePref(FAST_ON, false)
  const [fastOk, setFastOk] = usePref(FAST_OK, false)
  // In the Fast urPal app nothing of classic is ever shown: the sharing card, or the orb. (Known after the first render:
  // the page is built without an address.)
  const [fastApp, setFastApp] = useState(false)
  useLayoutEffect(() => setFastApp(FAST_APP), [])
  const fastUi = fastOn || fastApp
  const [fastLook] = useFastLook()
  const [fastAsk, setFastAsk] = useState(false)
  const fastCard = fastApp && fastAsk && !fastOk
  // In the Fast urPal app, after the sharing card was agreed to: Connect Chrome, until it's connected or skipped on this version.
  const [chromeAsk, setChromeAsk] = useState(false)
  const chromeChecked = useRef(false)
  // After that: what voice mode does (voice-intro.tsx), until it was used or put off.
  const [chromeKnown, setChromeKnown] = useState(false)
  const [voiceIntro, setVoiceIntro] = useState(false)
  const voiceShown = useRef(false)
  const [fastLoading, setFastLoading] = useState(false)
  // After an update: the card saying Fast urPal is now the default (fastIntroDue says when).
  const [fastIntro, setFastIntro] = useState(false)
  const fastCardRef = useRef(false)
  fastCardRef.current = fastAsk || fastIntro
  // A file-change sheet is open: the island widens so the sheet can lie on its side, in two panes.
  const [sheetOpen, setSheetOpen] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const quota = useQuota(`${refresh}-${page}-${status}-${steps.length}`)
  const update = useUpdate()
  const glanceItems = useGlance(`${refresh}-${status === 'idle'}`)
  const [introPhase, setIntroPhase] = useState<IntroPhase>('boot')
  const [isOpen, setIsOpen] = useState(false)
  const [glanceIndex, setGlanceIndex] = useState(0)
  const [lastActive, setLastActive] = useState(() => Date.now())
  const [now, setNow] = useState(() => Date.now())
  const closeTimerRef = useRef<number | undefined>(undefined)
  const revealTimer = useRef<number | undefined>(undefined)
  const submission = useRef(0)
  const isPointerInsideRef = useRef(false)
  const isComposerFocusedRef = useRef(false)
  const pageRef = useRef<Page>('home')
  pageRef.current = page
  // The key check-up card over the blurred page: suggested after a slow reply, or opened from Settings.
  const [checkup, setCheckup] = useState<'suggested' | 'manual' | null>(null)
  const checkupRef = useRef(checkup)
  checkupRef.current = checkup
  // The island is closing because an approval was just given: it shrinks back softly, like an app closing.
  const [softClose, setSoftClose] = useState(false)
  const messagesRef = useRef(messages)
  messagesRef.current = messages

  // The island's size follows whatever is showing (closed content or a page), measured and sprung to.
  const [shown, setShown] = useState<HTMLDivElement | null>(null)
  const [size, setSize] = useState<{ width: number; height: number } | null>(null)
  const measure = useCallback((element: HTMLDivElement | null) => { if (element) setShown(element) }, [])
  useLayoutEffect(() => {
    if (!shown) return
    const update = () => setSize(current => current && current.width === shown.offsetWidth && current.height === shown.offsetHeight
      ? current : { width: shown.offsetWidth, height: shown.offsetHeight })
    update()
    const observer = new ResizeObserver(update)
    observer.observe(shown)
    return () => observer.disconnect()
  }, [shown])

  useEffect(() => {
    const greetingTimer = window.setTimeout(() => setIntroPhase(phase => phase === 'boot' ? 'greeting' : phase), GREETING_DELAY_MS)
    const completeTimer = window.setTimeout(() => setIntroPhase('complete'), GREETING_DELAY_MS + GREETING_DURATION_MS)
    const clock = window.setInterval(() => setNow(Date.now()), 30_000)
    return () => {
      submission.current++
      window.clearTimeout(revealTimer.current)
      window.clearTimeout(greetingTimer)
      window.clearTimeout(completeTimer)
      window.clearTimeout(closeTimerRef.current)
      window.clearInterval(clock)
    }
  }, [])

  // Anything happening wakes Pal up.
  useEffect(() => { setLastActive(Date.now()) }, [status, isOpen, pendingApproval])
  const sleepy = introPhase === 'complete' && !isOpen && status === 'idle' && now - lastActive > SLEEP_AFTER_MS

  useEffect(() => {
    const isRotating = introPhase === 'complete' && !isOpen && status === 'idle'
    if (!isRotating) return
    const rotationTimer = window.setInterval(() => setGlanceIndex(index => index + 1), IDLE_PHRASE_INTERVAL_MS)
    return () => window.clearInterval(rotationTimer)
  }, [introPhase, isOpen, status])

  function openIsland() {
    cancelScheduledClose()
    setIntroPhase('complete')
    setSoftClose(false)
    setIsOpen(true)
  }

  function closeIsland(soft = false) {
    cancelScheduledClose()
    isComposerFocusedRef.current = false
    setSoftClose(soft)
    setIsOpen(false)
  }

  // Once Approve is clicked, the task carries on in the closed island; its answer opens the island again when it's done.
  async function decideAndClose(id: string, decision: 'run' | 'cancel' | 'trust') {
    const received = await decide(id, decision)
    if (!received || decision === 'cancel') return
    cancelScheduledClose()
    closeTimerRef.current = window.setTimeout(() => {
      // Stay open if another card came up meanwhile, or the check-up is showing.
      const another = messagesRef.current.some(message => message.approval && !message.approval.decision && message.approval.id !== id)
      if (!another && !checkupRef.current) closeIsland(true)
    }, APPROVED_HOLD_MS)
  }

  function cancelScheduledClose() {
    window.clearTimeout(closeTimerRef.current)
  }

  // A command waiting for Run/Cancel must be visible: open the island on Home and keep it open.
  const pendingApprovalRef = useRef(false)
  pendingApprovalRef.current = pendingApproval
  useEffect(() => {
    if (!pendingApproval) return
    window.clearTimeout(revealTimer.current)
    setPage('home')
    openIsland()
  }, [pendingApproval])

  function scheduleCloseWhenIdle(delay = IDLE_CLOSE_DELAY_MS) {
    if (isPointerInsideRef.current || isComposerFocusedRef.current || pendingApprovalRef.current || checkupRef.current || fastCardRef.current) return
    // Typing in a settings field or picking from a list keeps the island open.
    const active = document.activeElement
    if (active && active.closest('.urpal-region') && active.matches('input, textarea, select')) return
    cancelScheduledClose()
    closeTimerRef.current = window.setTimeout(() => closeIsland(), delay)
  }

  function openCheckup(kind: 'suggested' | 'manual') {
    checkupRef.current = kind
    cancelScheduledClose()
    setCheckup(kind)
  }

  function closeCheckup() {
    checkupRef.current = null
    setCheckup(null)
    scheduleCloseWhenIdle()
  }

  const working = status === 'working'

  async function submitTask(prompt: string, questionId?: string) {
    const id = ++submission.current
    window.clearTimeout(revealTimer.current)
    setPage('home')
    closeIsland()
    const completed = await send(prompt, questionId)
    if (submission.current !== id) return
    if (completed) {
      // The closed island shows the happy "done" face for a moment before the answer opens.
      closeIsland()
      revealTimer.current = window.setTimeout(revealResult, COMPLETION_HOLD_MS)
    } else {
      revealResult()
    }
  }

  // Fast urPal: the sharing card the first time, then the bolts, then the small island.
  function askFast() {
    if (fastOk) enterFast()
    else setFastAsk(true)
  }

  function enterFast() {
    setFastAsk(false)
    setFastOk(true)
    closeIsland()
    setFastLoading(true)
    setFastOn(true)
    window.setTimeout(() => setFastLoading(false), FAST_LOADING_MS)
  }

  // The Fast urPal app (Fast urPal.exe, Launcher.cs) opens with ?fast=1: straight into Fast mode, after the
  // sharing card if it was never agreed to. The 'Fast urPal is now the default' card isn't shown there.
  useEffect(() => {
    if (!FAST_APP || introPhase !== 'complete') return
    let live = true
    void loadPrefs().then(() => {
      if (!live || prefValue(FAST_ON) === 'on') return
      if (prefValue(FAST_OK) === 'on') return setFastOn(true)
      setFastAsk(true)
    })
    return () => { live = false }
  }, [introPhase])

  // The voice shortcut (Ctrl+Alt+M, ApprovalKeys.cs, from any app): voice mode on, or off again. Classic urPal moves to Fast first.
  const voiceKey = useRef(() => {})
  voiceKey.current = () => {
    if (voice) return void stop()
    if (status === 'working' || pendingApproval) return
    if (!fastOn) {
      if (!fastOk) {
        if (FAST_APP) setFastAsk(true)
        return
      }
      closeIsland()
      setFastOn(true)
    }
    void send(VOICE_PROMPT, undefined, 'voice')
  }
  useEffect(() => {
    const pressed = (event: Event) => { if ((event as CustomEvent).detail === 'voice') voiceKey.current() }
    window.addEventListener('urpal-approval-key', pressed)
    return () => window.removeEventListener('urpal-approval-key', pressed)
  }, [])

  // Fast urPal is the default: once per version (at most FAST_ASK_LIMIT times), the card asks to use it.
  const version = update?.current
  useEffect(() => {
    if (!version || introPhase !== 'complete' || FAST_APP) return
    let live = true
    void loadPrefs().then(() => {
      if (!live || !fastIntroDue(prefValue, version)) return
      setFastIntro(true)
      setPage('home')
      openIsland()
    })
    return () => { live = false }
  }, [version, introPhase])

  function keepClassic() {
    setFastIntro(false)
    setPrefValue(FAST_NO, String(Number(prefValue(FAST_NO) || 0) + 1))
    if (version) setPrefValue(FAST_ASKED, version)
    setFastOn(false)
  }

  function useFastDefault() {
    setFastIntro(false)
    if (version) setPrefValue(FAST_ASKED, version)
    enterFast()
  }

  // Connect Chrome: once Fast urPal was agreed to (just now, or before) and the bolts are gone. Shown again after an
  // update only if it was skipped and Chrome still isn't connected, or when Chrome runs an old copy of the extension.
  useEffect(() => {
    if (!fastApp || !fastOk || fastLoading || !version || introPhase !== 'complete' || chromeChecked.current) return
    chromeChecked.current = true
    void loadPrefs().then(() => {
      const known = prefValue(CHROME_OK) === 'on'
      if (known || !chromeAskDue(prefValue, version, false)) setChromeKnown(true) // the voice introduction doesn't wait for Chrome
      if (chromeAskDue(prefValue, version, false)) void lookForChrome(known, chromeIsOk, () => setChromeAsk(true)).finally(() => setChromeKnown(true))
    })
  }, [fastApp, fastOk, fastLoading, version, introPhase])

  function chromeIsOk() {
    setChromeAsk(false)
    if (prefValue(CHROME_OK) !== 'on') setPrefValue(CHROME_OK, 'on')
  }

  function skipChrome() {
    setChromeAsk(false)
    if (version) setPrefValue(CHROME_ASKED, version)
  }

  useEffect(() => {
    if (!chromeKnown || chromeAsk || fastLoading || status !== 'idle' || voiceShown.current || !voiceIntroDue(prefValue)) return
    const timer = window.setTimeout(() => { voiceShown.current = true; setVoiceIntro(true) }, VOICE_INTRO_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [chromeKnown, chromeAsk, fastLoading, status])
  const skipVoice = useCallback(() => {
    setVoiceIntro(false)
    setPrefValue(VOICE_INTRO, String(Number(prefValue(VOICE_INTRO) || 0) + 1))
  }, [])
  // Voice mode is on, by the mic or the shortcut: they know it now. A typed request puts the introduction off.
  const voiceOn = voice !== null
  useEffect(() => {
    if (voiceOn && fastApp && prefValue(VOICE_INTRO) !== 'done') {
      setVoiceIntro(false)
      setPrefValue(VOICE_INTRO, 'done')
    } else if (voiceIntro && status !== 'idle') skipVoice()
  }, [voiceOn, fastApp, voiceIntro, status, skipVoice])

  // Pal's eyes on the small island: back to the usual one, opened at Home when the full answer is wanted.
  function leaveFast(open: boolean) {
    setFastOn(false)
    if (open) {
      setPage('home')
      openIsland()
    }
  }

  function revealResult() {
    openIsland()
    scheduleCloseWhenIdle()
  }

  function handleToggleClick() {
    // The click that ends a drag doesn't open the island.
    if (justDragged.current) { justDragged.current = false; return }
    window.clearTimeout(revealTimer.current)
    if (isOpen) closeIsland()
    else openIsland()
  }

  // The red close button: on the open island's header, and sliding out of the closed island on hover.
  const [hovered, setHovered] = useState(false)
  // Report a problem: undefined = closed, null = the last task's log, text = that task's (from "Report this" or the tray).
  const [reportTask, setReportTask] = useState<string | null | undefined>(undefined)
  useEffect(() => {
    const show = (event: Event) => { setReportTask((event as CustomEvent).detail ?? null); setPage('home'); openIsland() }
    window.addEventListener('urpal-report', show)
    // The What's new tour's "Show me": open the settings page with the new switches.
    const go = (event: Event) => { const to = (event as CustomEvent).detail; if (typeof to === 'string') setPage(to as Page); openIsland() }
    window.addEventListener('urpal-open-page', go)
    return () => { window.removeEventListener('urpal-report', show); window.removeEventListener('urpal-open-page', go) }
  })
  const [quitting, setQuitting] = useState(false)
  // Quitting says goodbye slowly: an open island first shrinks back, Pal says "See you soon" letter by letter,
  // closes its eyes, and the island floats up into the edge of the screen. Then urPal quits.
  const [farewell, setFarewell] = useState<'' | 'bye' | 'away'>('')
  function quit() {
    if (quitting) return
    setQuitting(true)
    const goodbye = () => {
      setFarewell('bye')
      window.setTimeout(() => setFarewell('away'), FAREWELL_BYE_MS)
      window.setTimeout(quitUrPal, FAREWELL_BYE_MS + FAREWELL_AWAY_MS)
    }
    if (isOpen) { closeIsland(true); window.setTimeout(goodbye, 600) }
    else goodbye()
  }

  // A click anywhere outside the island hides it (the launcher sees the click: it passes through to the app
  // under it, so the page can't). Not while a card waits for Run/Cancel or the check-up is showing.
  const outsideRef = useRef<() => void>(() => {})
  outsideRef.current = () => {
    if (!isOpen || pendingApprovalRef.current || checkupRef.current) return
    window.clearTimeout(revealTimer.current)
    closeIsland()
  }
  useEffect(() => {
    const listener = () => outsideRef.current()
    window.addEventListener('urpal-outside', listener)
    return () => window.removeEventListener('urpal-outside', listener)
  }, [])

  // The island moves to the left side while an app's window lies under the top of the screen, and back when
  // the top is clear (Launcher.cs watches). It never moves while open, hovered or greeting, so it never slides
  // out from under the pointer; it moves as soon as it's closed again.
  const wantedSide = useWantedSide()
  const [moveAside, setMoveAside] = usePref(MOVE_ASIDE)
  const [quiet] = usePref(QUIET, false)
  const [side, setSide] = useState<Side>('top')
  const mover = useRef<HTMLDivElement>(null)
  useDive(mover, { on: fastUi, look: fastLook, working: status === 'working', asking: !!pendingApproval })
  const [pin, setPin] = usePin()
  const target: Side = pin ?? (moveAside ? wantedSide : 'top')
  useEffect(() => {
    if (target === side || isOpen || hovered || introPhase !== 'complete') return
    const timer = window.setTimeout(() => moveTo(target), 150)
    return () => window.clearTimeout(timer)
  }, [target, side, isOpen, hovered, introPhase])
  const moving = useRef(false)
  async function moveTo(next: Side) {
    const element = mover.current
    if (!element || moving.current) return
    moving.current = true
    const root = document.documentElement
    root.setAttribute('data-urpal-moving', '')
    const quick = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const into = (where: Side) => where === 'left' ? 'translateX(-110%)' : 'translateY(-110%)'
    try {
      // Tuck into the edge it hangs from...
      const tuck = element.animate([{ transform: 'none', opacity: 1 }, { transform: into(side), opacity: 0 }],
        { duration: quick ? 0 : TUCK_MS, easing: 'cubic-bezier(.4,0,1,1)', fill: 'forwards' })
      await tuck.finished
      flushSync(() => setSide(next))
      tuck.cancel()
      // ...and slide out of the other one.
      await element.animate([{ transform: into(next), opacity: 0 }, { transform: 'none', opacity: 1 }],
        { duration: quick ? 0 : SLIDE_MS, easing: 'cubic-bezier(.2,.8,.2,1)' }).finished
    } catch { /* interrupted: it simply shows where it is */ } finally {
      root.removeAttribute('data-urpal-moving')
      moving.current = false
    }
  }

  // Drag the closed island (or the eyes): let go near the left edge and it stays on the left, near the top and
  // it stays at the top, anywhere else and it goes back to moving by itself. A short click still opens it.
  type Drop = Side | 'auto'
  const drag = useRef<{ x: number; y: number; id: number; moved: boolean } | null>(null)
  const justDragged = useRef(false)
  const [dropHint, setDropHint] = useState<Drop | null>(null)
  function dropZone(x: number, y: number): Drop {
    if (x < Math.min(180, window.innerWidth * 0.12)) return 'left'
    if (y < Math.min(140, window.innerHeight * 0.14)) return 'top'
    return 'auto'
  }
  function handleDragStart(event: ReactPointerEvent<HTMLDivElement>) {
    // Not in the Fast app: the drag holds on to the mouse, and a first click on the card's buttons did nothing.
    if (isOpen || fastUi || event.button !== 0 || moving.current) return
    if ((event.target as Element).closest('[aria-label="Quit urPal"]')) return  // the red button is just a button
    drag.current = { x: event.clientX, y: event.clientY, id: event.pointerId, moved: false }
    // Hold on to the mouse from the press, so even a quick flick off the island still drags it.
    event.currentTarget.setPointerCapture(event.pointerId)
  }
  function handleDragMove(event: ReactPointerEvent<HTMLDivElement>) {
    const current = drag.current
    if (!current || current.id !== event.pointerId || !mover.current) return
    const dx = event.clientX - current.x, dy = event.clientY - current.y
    if (!current.moved) {
      if (Math.hypot(dx, dy) < 8) return
      current.moved = true
      document.documentElement.setAttribute('data-urpal-moving', '')  // the window's shape follows it every frame
    }
    mover.current.style.transform = `translate(${dx}px, ${dy}px)`
    setDropHint(dropZone(event.clientX, event.clientY))
  }
  function handleDragEnd(event: ReactPointerEvent<HTMLDivElement>) {
    const current = drag.current
    drag.current = null
    const element = mover.current
    if (current && !current.moved) {
      // A press and release without moving is a click. Holding the mouse sends the click to the island itself,
      // not the button inside, so open or close it here (and ignore the button's click if it comes too).
      if (event.type === 'pointerup') { handleToggleClick(); justDragged.current = true; window.setTimeout(() => { justDragged.current = false }, 400) }
      return
    }
    if (!current?.moved || !element) return
    justDragged.current = true
    window.setTimeout(() => { justDragged.current = false }, 400)
    setDropHint(null)
    const zone = dropZone(event.clientX, event.clientY)
    const next: Side = zone === 'auto' ? (moveAside ? wantedSide : 'top') : zone
    // Snap from where it was let go into its place, at the side it now belongs to.
    const before = element.getBoundingClientRect()
    element.style.transform = ''
    flushSync(() => { setPin(zone === 'auto' ? null : zone); setSide(next) })
    const after = element.getBoundingClientRect()
    const root = document.documentElement
    const quick = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    element.animate([{ transform: `translate(${before.left - after.left}px, ${before.top - after.top}px)` }, { transform: 'none' }],
      { duration: quick ? 0 : 380, easing: 'cubic-bezier(.2,.9,.25,1.1)' })
      .finished.catch(() => {}).finally(() => root.removeAttribute('data-urpal-moving'))
  }

  // Just after opening or closing on the left edge, the island moves like a drawer; otherwise (changing page) it springs as usual.
  const [drawer, setDrawer] = useState(false)
  const lastOpen = useRef(isOpen)
  useEffect(() => {
    if (lastOpen.current === isOpen) return
    lastOpen.current = isOpen
    if (side !== 'left') return
    setDrawer(true)
    const timer = window.setTimeout(() => setDrawer(false), 750)
    return () => window.clearTimeout(timer)
  }, [isOpen, side])

  function handlePointerEnter() {
    isPointerInsideRef.current = true
    setHovered(true)
    setLastActive(Date.now())
    cancelScheduledClose()
  }

  function handlePointerLeave() {
    isPointerInsideRef.current = false
    setHovered(false)
    scheduleCloseWhenIdle(LEAVE_CLOSE_DELAY_MS)
  }

  function handleComposerFocusChange(isFocused: boolean) {
    isComposerFocusedRef.current = isFocused
    if (isFocused) cancelScheduledClose()
    else scheduleCloseWhenIdle()
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== 'Escape') return
    window.clearTimeout(revealTimer.current)
    if (checkupRef.current) {
      closeCheckup()
      return
    }
    if (page in SETTINGS_PAGES || page === 'quota') setPage('library')
    else closeIsland()
  }

  function openTile(id: TileId) {
    setPage(id)
  }

  const lastMessage = messages[messages.length - 1]
  const busy = status === 'working' && /^Gemini is busy/.test(lastMessage?.text ?? '')
  const glance = glanceItems.length ? glanceItems[glanceIndex % glanceItems.length] : null
  const tab: Tab = page === 'home' || page === 'history' || page === 'library' || page === 'autopilot' || page === 'settings' ? page : 'library'
  const isSubPage = tab === 'library' && page !== 'library'
  const title = page === 'home' ? <Wordmark /> : page === 'library' ? 'Library' : TILES[page as TileId]?.title ?? <Wordmark />

  // Pal's face in the open island's header.
  const current = steps[steps.length - 1]
  const [headMood, headColor]: [Mood, string] = pendingApproval ? ['wide', PAL.amber]
    : status === 'working' ? [busy ? 'dizzy' : lookFor(current) === THINKING ? 'think' : 'look-l', busy ? PAL.amber : PAL.accent]
      : status === 'done' ? ['happy', PAL.mint] : status === 'error' ? ['sad', PAL.red] : ['rest', PAL.accent]
  const headline = pendingApproval ? 'Needs you' : status === 'working' ? activity : greeting()

  const home = (
    <IslandPanel
      key="panel"
      messages={messages}
      isWorking={status === 'working'}
      onSend={submitTask}
      onDecide={decideAndClose}
      onComposerFocusChange={handleComposerFocusChange}
      onSheetChange={setSheetOpen}
      glance={glanceItems}
      modePill={<ModePill onFast={askFast} />}
      quota={quota}
    />
  )

  let body
  if (page === 'home') body = home
  else if (page === 'library') body = <LibraryGrid onOpen={openTile} />
  else {
    const part = SETTINGS_PAGES[page]
    body = (
      <div className="urpal-page sheet-scroll overflow-y-auto px-5 pb-5">
        {page === 'history' ? (
          <HistoryPage refreshKey={`${refresh}-${status}`} onRunAgain={request => void submitTask(request)}
            onClear={async () => { window.clearTimeout(revealTimer.current); await clearHistory(); setRefresh(n => n + 1) }} />
        ) : page === 'autopilot' ? <AutopilotPage />
          : page === 'settings' ? <SettingsPage onChanged={() => setRefresh(n => n + 1)} onCheckup={() => openCheckup('manual')} />
          : page === 'quota' ? <QuotaCard quota={quota} />
          : part ? <SettingsParts key={part} parts={[part]} onChanged={() => setRefresh(n => n + 1)} onCheckup={() => openCheckup('manual')} /> : null}
      </div>
    )
  }

  const kind = page === 'home' ? 'home' : page === 'library' ? 'library' : 'other'
  const openWidth = sheetOpen && page === 'home' ? PAGE_WIDTH.sheet : PAGE_WIDTH[kind]

  if (page === 'home' && reportTask !== undefined) body = <ReportPanel task={reportTask} onClose={() => setReportTask(undefined)} />
  useEffect(() => { if (!isOpen) setReportTask(undefined) }, [isOpen])
  // Out of sight over a full-screen app, or until needed (Settings > On the island).
  const away = useAway({ open: isOpen || fastCard, hovered, needsYou: !!pendingApproval, working: status === 'working', intro: introPhase !== 'complete' })

  const header = page === 'library' ? null : (
    <div className="relative flex h-[60px] items-center gap-2 px-6">
      {isSubPage && (
        <button type="button" onClick={() => setPage('library')} aria-label="Back to the library" title="Back"
          className="-ml-2 grid size-8 shrink-0 place-items-center rounded-full text-white/80 hover:bg-white/10 hover:text-white">
          <ChevronLeft className="size-5" strokeWidth={2.6} aria-hidden="true" />
        </button>
      )}
      <button type="button" aria-expanded={isOpen} aria-controls="jarvis-panel" onClick={handleToggleClick}
        className="flex min-w-0 flex-1 items-center gap-3 self-stretch text-left outline-none focus-visible:ring-2 focus-visible:ring-[#a5adff]">
        {page === 'home' && <PalEyes mood={headMood} color={headColor} size="lg" />}
        <span className="shrink-0 text-[17px] font-semibold">{title}</span>
        {headline && page === 'home' && (
          <>
            <span className="size-1 shrink-0 rounded-full bg-white/45" />
            <span className="min-w-0 truncate text-[15px] font-medium" style={{ color: pendingApproval ? PAL.amber : 'rgb(255 255 255 / .55)' }}>{headline}</span>
          </>
        )}
      </button>
      {status === 'working' && <StopButton onStop={() => void stop()} stopping={stopping} className="ml-2" />}
      {page === 'home' && <ReportButton className="ml-2" />}
      <QuitButton onQuit={quit} size={16} className="ml-3" />
      {page === 'home' && (
        <InfoTip title="Quit urPal" className="ml-1.5">
          The red button closes urPal completely, including tasks still running: click it, then click Quit urPal to be sure.
          Start it again from the Start menu. To just hide the island, click anywhere outside it.
        </InfoTip>
      )}
    </div>
  )

  // Fast urPal always hangs from the top: it's small enough to stay out of the way there.
  const at: Side = fastUi ? 'top' : side
  return (
    <div className={cn('pointer-events-none fixed z-50 flex',
      at === 'left' ? 'inset-y-0 left-0 items-center' : 'inset-x-0 top-0 justify-center px-3')}>
      <UpdatePopup update={update} side={side} look={fastUi ? fastLook : undefined} visible={(!fastUi || (fastOk && !chromeAsk && !fastLoading && !hovered && !voiceIntro && !picture)) && !isOpen && !quitting && !away && introPhase === 'complete' && status === 'idle'} />
      {fastUi && picture && !quitting && !away && !pendingApproval && <PictureCard shown={picture} island={mover} onClose={wipePicture} />}
      <div ref={mover} className={cn('relative flex', at === 'left' ? 'flex-row items-center' : 'flex-col items-center')}
        onPointerEnter={handlePointerEnter} onPointerLeave={handlePointerLeave} onKeyDown={handleKeyDown}>
        {/* The island hangs from the top edge (or, moved aside, from the left edge); its shoulders curve into the edge like a notch. */}
        <div className={cn('urpal-region pointer-events-auto relative', dropHint && 'cursor-grabbing')} data-open={isOpen && !fastUi} data-side={at}
          data-fast={fastUi || undefined} style={fastCard || (fastApp && chromeAsk) ? { borderRadius: 26 } : undefined} data-farewell={farewell || undefined} data-away={away || undefined}
          onPointerDown={handleDragStart} onPointerMove={handleDragMove} onPointerUp={handleDragEnd} onPointerCancel={handleDragEnd}>
          {fastCard ? (
            <FastConsent look={fastLook} onCancel={() => setFastAsk(false)} onContinue={enterFast} />
          ) : fastApp && fastOk && chromeAsk && status === 'idle' ? (
            <ChromeConnect look={fastLook} onSkip={skipChrome} onDone={chromeIsOk} frame={mover} />
          ) : fastApp && !fastOk ? (
            // Cancel was pressed: only the orb is left, and it does nothing but bring the card back.
            <div role="button" tabIndex={0} aria-label="Turn on Fast urPal" title="Turn on Fast urPal" className="cursor-pointer rounded-[24px] outline-none focus-visible:ring-2 focus-visible:ring-white"
              onClick={() => setFastAsk(true)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); setFastAsk(true) } }}>
              <div inert className="pointer-events-none">
                <FastIsland look={fastLook} loading={false} status="idle" activity="" stopping={false} messages={NO_MESSAGES} quota={null} reportTask={undefined}
                  onReportClose={nothing} onSend={nothing} onVoice={nothing} voice={null} onStop={nothing} onDecide={notAsked} onNormal={nothing} />
              </div>
            </div>
          ) : fastUi ? (
            <FastIsland look={fastLook} loading={fastLoading} status={status} activity={activity} stopping={stopping} messages={messages}
              quota={quota} reportTask={reportTask} onReportClose={() => setReportTask(undefined)} onSkipVoice={voiceIntro && !quitting ? skipVoice : undefined}
              onSend={prompt => void send(prompt, undefined, true)} onVoice={() => void send(VOICE_PROMPT, undefined, 'voice')} voice={voice} agents={agents} onStop={() => void stop()} onDecide={decideAndClose} onNormal={leaveFast} />
          ) : (<>
          <span className="urpal-shoulder urpal-shoulder-left" aria-hidden="true" />
          <span className="urpal-shoulder urpal-shoulder-right" aria-hidden="true" />
          <motion.div
            data-open={isOpen}
            data-page={kind}
            data-sheet={isOpen && sheetOpen && page === 'home'}
            className="jarvis-shell relative overflow-clip text-white"
            initial={false}
            animate={size ?? undefined}
            transition={side === 'left' && drawer ? (isOpen ? DRAWER_OPEN : DRAWER_CLOSE) : softClose && !isOpen ? APP_CLOSE : MORPH}
          >
            {/* A wide stage centred on the island: what shows sits in its middle, so the island grows and shrinks
                evenly around it while the old view fades out and the new one fades in. */}
            <div className={cn('absolute top-0 flex w-[900px] flex-col',
              side === 'left' ? 'left-0 items-start' : 'left-1/2 -translate-x-1/2 items-center')}>
              <AnimatePresence mode="popLayout" initial={false} custom={softClose}>
                <motion.div
                  key={isOpen ? `open-${page}` : 'closed'}
                  id={isOpen ? 'jarvis-panel' : undefined}
                  className="shrink-0"
                  style={{ width: isOpen ? `min(${openWidth}px, calc(100vw - 1.5rem))` : 'max-content', transformOrigin: side === 'left' ? 'center left' : 'top center' }}
                  custom={softClose}
                  variants={side === 'left' ? VIEW_LEFT : VIEW}
                  initial="hidden"
                  animate="shown"
                  exit="gone"
                >
                  {/* One column that can shrink: a long line of text inside a page is cut short instead of widening the island. */}
                  <div ref={measure} className="grid grid-cols-[minmax(0,1fr)]">
                    {isOpen ? (
                      <>
                        {/* The page and the check-up card share one grid cell: the island fits whichever is taller,
                            and the page blurs behind the card. Only urPal blurs, never the desktop. */}
                        <motion.div className="[grid-area:1/1]" inert={checkup !== null || fastAsk || fastIntro}
                          animate={checkup || fastAsk || fastIntro ? { filter: 'blur(14px)', opacity: 0.4, scale: 0.97 } : { filter: 'blur(0px)', opacity: 1, scale: 1 }}
                          transition={FADE}>
                          {header}
                          {body}
                        </motion.div>
                        <AnimatePresence>
                          {checkup && (
                            <div key="checkup" className="z-10 grid place-items-center p-5 [grid-area:1/1]">
                              <KeyCheckup suggested={checkup === 'suggested'} onClose={closeCheckup} />
                            </div>
                          )}
                          {(fastAsk || fastIntro) && !checkup && (
                            <div key="fast" className="z-10 grid place-items-center p-5 [grid-area:1/1]">
                              {fastIntro
                                ? <FastConsent intro onCancel={keepClassic} onContinue={useFastDefault} />
                                : <FastConsent onCancel={() => setFastAsk(false)} onContinue={enterFast} />}
                            </div>
                          )}
                        </AnimatePresence>
                      </>
                    ) : (
                      <div className="flex items-center">
                        <button type="button" aria-expanded={isOpen} aria-controls="jarvis-panel" onClick={handleToggleClick}
                          className="block outline-none focus-visible:ring-2 focus-visible:ring-[#a5adff]">
                          <ClosedIsland phase={introPhase} status={status} activity={activity} needsYou={pendingApproval} steps={steps}
                            startedAt={startedAt} finishedAt={finishedAt} busy={busy} failed={false} glance={glance} update={update} sleepy={sleepy}
                            compact={side === 'left'} quiet={quiet} hovered={hovered} farewell={farewell !== ''} />
                        </button>
                        {/* On hover the island grows to the right and the red close button rolls in. */}
                        <AnimatePresence initial={false}>
                          {(hovered || quitting) && !farewell && introPhase === 'complete' && (
                            <motion.span key="quit" className="flex h-full items-center overflow-hidden"
                              initial={{ width: 0, opacity: 0 }} animate={{ width: 'auto', opacity: 1 }} exit={{ width: 0, opacity: 0 }}
                              transition={MORPH}>
                              {status === 'working' && (
                                <span className="mr-2.5 grid"><StopButton onStop={() => void stop()} stopping={stopping} compact /></span>
                              )}
                              <motion.span className="mr-4 grid"
                                initial={{ scale: 0.2, rotate: -120 }} animate={{ scale: 1, rotate: 0 }} exit={{ scale: 0.2, rotate: -120 }}
                                transition={{ type: 'spring', stiffness: 380, damping: 17, delay: 0.05 }}>
                                <QuitButton onQuit={quit} size={15} />
                              </motion.span>
                            </motion.span>
                          )}
                        </AnimatePresence>
                      </div>
                    )}
                  </div>
                </motion.div>
              </AnimatePresence>
            </div>
          </motion.div>
          </>)}
        </div>

        {dropHint && (
          <dialog open aria-live="polite"
            className="pointer-events-none absolute top-full left-0 m-0 mt-3 rounded-full border border-white/15 bg-black px-3.5 py-1.5 text-[13px] font-semibold whitespace-nowrap text-white">
            {dropHint === 'left' ? 'Stay on the left' : dropHint === 'top' ? 'Stay at the top' : 'Move by itself'}
          </dialog>
        )}
        <AnimatePresence>
          {isOpen && !fastUi && (
            <motion.div key="tabs" className={cn('flex gap-5', side === 'left' ? 'ml-4 flex-col' : 'mt-4')}
              initial={{ opacity: 0, filter: 'blur(6px)' }} animate={{ opacity: 1, filter: 'blur(0px)' }}
              exit={{ opacity: 0, filter: 'blur(6px)', transition: { duration: 0.14 } }} transition={FADE}>
              {TAB_GROUPS.map((group, index) => (
                // Each open <dialog> is part of the island's clickable area (see Launcher.cs), so the gap between pills stays click-through.
                <dialog key={index} open aria-label={index ? 'More pages' : 'urPal pages'}
                  className={cn('urpal-pill pointer-events-auto relative m-0 flex gap-0.5 rounded-full p-1 text-white', side === 'left' && 'flex-col')}>
                  {group.map(item => {
                    const active = item.id === tab
                    return (
                      <button key={item.id} type="button" onClick={() => setPage(item.id)} aria-current={active ? 'page' : undefined}
                        aria-label={item.title}
                        className={cn('relative grid h-[36px] w-[50px] place-items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff]',
                          active ? 'text-white' : 'text-white/75 hover:bg-white/10 hover:text-white')}>
                        {active && (
                          <motion.span layoutId={`tab-active-${index}`} transition={MORPH} aria-hidden="true"
                            className="absolute inset-0 rounded-full bg-white/[0.2] shadow-[inset_0_1px_0_rgba(255,255,255,.22)]" />
                        )}
                        <TabGlyph name={item.id} className="relative size-[18px] drop-shadow-[0_1px_1px_rgba(0,0,0,.45)]" />
                      </button>
                    )
                  })}
                </dialog>
              ))}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
