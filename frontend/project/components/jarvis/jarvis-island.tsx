'use client'

import { ChevronLeft } from 'lucide-react'
import { AnimatePresence, motion, type Variants } from 'motion/react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react'
import { IDLE_PHRASE_INTERVAL_MS } from '@/lib/jarvis/idle-phrases'
import { useJarvis } from '@/lib/jarvis/use-jarvis'
import { lookFor, THINKING } from '@/lib/jarvis/steps'
import { cn } from '@/lib/utils'
import { ClosedIsland } from './closed-island'
import { useGlance } from './glance'
import { UpdatePopup, useUpdate } from './update-popup'
import { IslandPanel } from './island-panel'
import { KeyCheckup } from './key-checkup'
import { AutopilotPage, HistoryPage, QuotaCard, SettingsPage, SettingsParts, useQuota, type SettingsPart } from './library'
import { LibraryGrid, TILES, type TileId } from './library-grid'
import { PAL, PalEyes, type Mood } from './pal-eyes'
import { QuitButton, quitUrPal } from './quit-button'
import { TabGlyph } from './tile-icons'
import { Wordmark } from './wordmark'

const GREETING_DELAY_MS = 350
const GREETING_DURATION_MS = 2600
const IDLE_CLOSE_DELAY_MS = 10_000
/** After the pointer leaves the open island. */
const LEAVE_CLOSE_DELAY_MS = 2_500
const COMPLETION_HOLD_MS = 3500
/** After this long with nothing happening, Pal's eyes close until you hover. */
const SLEEP_AFTER_MS = 10 * 60_000
/** After a slow task, the check-up suggestion waits this long once the answer shows, so it can be read first. */
const CHECKUP_DELAY_MS = 3_500
/** After Approve, the card shows "Approved" for this long before the island shrinks back while the task goes on. */
const APPROVED_HOLD_MS = 700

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
/** Closing after Approve, like closing an app: a slower, softer spring while the page shrinks into the island. */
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

export function JarvisIsland() {
  const { status, activity, messages, send, clearHistory, decide, pendingApproval, steps, startedAt, finishedAt, checkupOffered, clearCheckupOffer } = useJarvis()
  const [page, setPage] = useState<Page>('home')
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
  async function decideAndClose(id: string, decision: 'run' | 'cancel') {
    const received = await decide(id, decision)
    if (!received || decision !== 'run') return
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
    if (isPointerInsideRef.current || isComposerFocusedRef.current || pendingApprovalRef.current || checkupRef.current) return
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

  // Once a slow task is over and its answer is showing, suggest the check-up (the island stays open for it).
  const working = status === 'working'
  useEffect(() => {
    if (!checkupOffered || checkup || !isOpen || working || pendingApproval) return
    const timer = window.setTimeout(() => { clearCheckupOffer(); openCheckup('suggested') }, CHECKUP_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [checkupOffered, checkup, isOpen, working, pendingApproval, clearCheckupOffer])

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

  function revealResult() {
    openIsland()
    scheduleCloseWhenIdle()
  }

  function handleToggleClick() {
    window.clearTimeout(revealTimer.current)
    if (isOpen) closeIsland()
    else openIsland()
  }

  // The red close button: on the open island's header, and sliding out of the closed island on hover.
  const [hovered, setHovered] = useState(false)
  const [quitting, setQuitting] = useState(false)
  function quit() {
    if (quitting) return
    setQuitting(true)
    // An open island first shrinks back with the usual app-style close, then urPal quits.
    if (isOpen) { closeIsland(true); window.setTimeout(quitUrPal, 650) }
    else window.setTimeout(quitUrPal, 220)
  }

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
      <QuitButton onQuit={quit} size={16} className="ml-3" />
    </div>
  )

  return (
    <div className="pointer-events-none fixed inset-x-0 top-0 z-50 flex justify-center px-3">
      <UpdatePopup update={update} visible={!isOpen && introPhase === 'complete' && status === 'idle'} />
      <div className="flex flex-col items-center" onPointerEnter={handlePointerEnter} onPointerLeave={handlePointerLeave} onKeyDown={handleKeyDown}>
        {/* The island hangs from the top edge; its shoulders curve into the edge like a notch. */}
        <div className="urpal-region pointer-events-auto relative" data-open={isOpen}>
          <span className="urpal-shoulder urpal-shoulder-left" aria-hidden="true" />
          <span className="urpal-shoulder urpal-shoulder-right" aria-hidden="true" />
          <motion.div
            data-open={isOpen}
            data-page={kind}
            data-sheet={isOpen && sheetOpen && page === 'home'}
            className="jarvis-shell relative overflow-hidden text-white"
            initial={false}
            animate={size ?? undefined}
            transition={softClose && !isOpen ? APP_CLOSE : MORPH}
          >
            {/* A wide stage centred on the island: what shows sits in its middle, so the island grows and shrinks
                evenly around it while the old view fades out and the new one fades in. */}
            <div className="absolute top-0 left-1/2 flex w-[900px] -translate-x-1/2 flex-col items-center">
              <AnimatePresence mode="popLayout" initial={false} custom={softClose}>
                <motion.div
                  key={isOpen ? `open-${page}` : 'closed'}
                  id={isOpen ? 'jarvis-panel' : undefined}
                  className="shrink-0"
                  style={{ width: isOpen ? `min(${openWidth}px, calc(100vw - 1.5rem))` : 'max-content', transformOrigin: 'top center' }}
                  custom={softClose}
                  variants={VIEW}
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
                        <motion.div className="[grid-area:1/1]" inert={checkup !== null}
                          animate={checkup ? { filter: 'blur(14px)', opacity: 0.4, scale: 0.97 } : { filter: 'blur(0px)', opacity: 1, scale: 1 }}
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
                        </AnimatePresence>
                      </>
                    ) : (
                      <div className="flex items-center">
                        <button type="button" aria-expanded={isOpen} aria-controls="jarvis-panel" onClick={handleToggleClick}
                          className="block outline-none focus-visible:ring-2 focus-visible:ring-[#a5adff]">
                          <ClosedIsland phase={introPhase} status={status} activity={activity} needsYou={pendingApproval} steps={steps}
                            startedAt={startedAt} finishedAt={finishedAt} busy={busy} failed={false} glance={glance} update={update} sleepy={sleepy} />
                        </button>
                        {/* On hover the island grows to the right and the red close button rolls in. */}
                        <AnimatePresence initial={false}>
                          {(hovered || quitting) && introPhase === 'complete' && (
                            <motion.span key="quit" className="flex h-full items-center overflow-hidden"
                              initial={{ width: 0, opacity: 0 }} animate={{ width: 31, opacity: 1 }} exit={{ width: 0, opacity: 0 }}
                              transition={MORPH}>
                              <motion.span className="grid"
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
        </div>

        <AnimatePresence>
          {isOpen && (
            <motion.div key="tabs" className="mt-4 flex gap-5"
              initial={{ opacity: 0, filter: 'blur(6px)' }} animate={{ opacity: 1, filter: 'blur(0px)' }}
              exit={{ opacity: 0, filter: 'blur(6px)', transition: { duration: 0.14 } }} transition={FADE}>
              {TAB_GROUPS.map((group, index) => (
                // Each open <dialog> is part of the island's clickable area (see Launcher.cs), so the gap between pills stays click-through.
                <dialog key={index} open aria-label={index ? 'More pages' : 'urPal pages'}
                  className="urpal-pill pointer-events-auto relative m-0 flex gap-0.5 rounded-full p-1 text-white">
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
