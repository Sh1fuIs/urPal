'use client'

import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { IDLE_PHRASE_INTERVAL_MS, IDLE_PHRASES } from '@/lib/jarvis/idle-phrases'
import { useJarvis } from '@/lib/jarvis/use-jarvis'
import { cn } from '@/lib/utils'
import { AnimatedGreeting } from './animated-greeting'
import { IslandPanel } from './island-panel'
import { StatusOrb } from './status-orb'

const GREETING_TEXT = 'Jarvis says Hi!'
const GREETING_DELAY_MS = 350
const GREETING_DURATION_MS = 2600
const IDLE_CLOSE_DELAY_MS = 10_000
const COMPLETION_HOLD_MS = 3500

type IntroPhase = 'boot' | 'greeting' | 'complete'
type IslandLabel = { key: string; content: ReactNode }

export function JarvisIsland() {
  const { status, activity, messages, send, clearHistory, decide, pendingApproval } = useJarvis()
  const [introPhase, setIntroPhase] = useState<IntroPhase>('boot')
  const [isOpen, setIsOpen] = useState(false)
  const [phraseIndex, setPhraseIndex] = useState(0)
  const closeTimerRef = useRef<number | undefined>(undefined)
  const revealTimer = useRef<number | undefined>(undefined)
  const submission = useRef(0)
  const isPointerInsideRef = useRef(false)
  const isComposerFocusedRef = useRef(false)

  useEffect(() => {
    const greetingTimer = window.setTimeout(() => setIntroPhase(phase => phase === 'boot' ? 'greeting' : phase), GREETING_DELAY_MS)
    const completeTimer = window.setTimeout(
      () => setIntroPhase('complete'),
      GREETING_DELAY_MS + GREETING_DURATION_MS,
    )
    return () => {
      submission.current++
      window.clearTimeout(revealTimer.current)
      window.clearTimeout(greetingTimer)
      window.clearTimeout(completeTimer)
      window.clearTimeout(closeTimerRef.current)
    }
  }, [])

  useEffect(() => {
    const isRotating = introPhase === 'complete' && !isOpen && status === 'idle'
    if (!isRotating) return

    const rotationTimer = window.setInterval(
      () => setPhraseIndex(index => (index + 1) % IDLE_PHRASES.length),
      IDLE_PHRASE_INTERVAL_MS,
    )
    return () => window.clearInterval(rotationTimer)
  }, [introPhase, isOpen, status])

  function openIsland() {
    cancelScheduledClose()
    setIntroPhase('complete')
    setIsOpen(true)
  }

  function closeIsland() {
    cancelScheduledClose()
    isComposerFocusedRef.current = false
    setIsOpen(false)
  }

  function cancelScheduledClose() {
    window.clearTimeout(closeTimerRef.current)
  }

  // A command waiting for Run/Cancel must be visible: open the island and keep it open.
  const pendingApprovalRef = useRef(false)
  pendingApprovalRef.current = pendingApproval
  useEffect(() => {
    if (!pendingApproval) return
    window.clearTimeout(revealTimer.current)
    openIsland()
  }, [pendingApproval])

  function scheduleCloseWhenIdle() {
    if (isPointerInsideRef.current || isComposerFocusedRef.current || pendingApprovalRef.current) return
    cancelScheduledClose()
    closeTimerRef.current = window.setTimeout(closeIsland, IDLE_CLOSE_DELAY_MS)
  }

  async function submitTask(prompt: string, questionId?: string) {
    const id = ++submission.current
    window.clearTimeout(revealTimer.current)
    closeIsland()
    const completed = await send(prompt, questionId)
    if (submission.current !== id) return
    if (completed) {
      // The compact completion artwork can replace the current done label during this hold.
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
    if (isOpen) {
      closeIsland()
    } else {
      openIsland()
    }
  }

  function handlePointerEnter() {
    isPointerInsideRef.current = true
    cancelScheduledClose()
  }

  function handlePointerLeave() {
    isPointerInsideRef.current = false
    scheduleCloseWhenIdle()
  }

  function handleComposerFocusChange(isFocused: boolean) {
    isComposerFocusedRef.current = isFocused
    if (isFocused) {
      cancelScheduledClose()
    } else {
      scheduleCloseWhenIdle()
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      window.clearTimeout(revealTimer.current)
      closeIsland()
    }
  }

  const label = getIslandLabel(introPhase, status, activity, isOpen, phraseIndex)

  return (
    <div className="pointer-events-none fixed inset-x-0 top-3 z-50 flex justify-center px-3">
      <div
        data-open={isOpen}
        onPointerEnter={handlePointerEnter}
        onPointerLeave={handlePointerLeave}
        onKeyDown={handleKeyDown}
        className={cn(
          'jarvis-shell pointer-events-auto overflow-hidden bg-black text-white ring-1 ring-white/10 shadow-[0_12px_32px_-8px_rgba(0,0,0,0.55)]',
        )}
      >
        <button
          type="button"
          aria-expanded={isOpen}
          aria-controls="jarvis-panel"
          onClick={handleToggleClick}
          className={cn(
            'relative flex items-center gap-3 text-[15px] font-medium outline-none focus-visible:ring-2 focus-visible:ring-sky-400',
            isOpen ? 'h-14 w-full px-5' : 'h-12 px-5',
          )}
        >
          <StatusOrb status={status} />
          <AnimatePresence mode="popLayout" initial={false}>
            {label && (
              <motion.span
                key={label.key}
                initial={{ opacity: 0, y: 6, filter: 'blur(4px)' }}
                animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
                exit={{ opacity: 0, y: -6, filter: 'blur(4px)' }}
                transition={{ duration: 0.2 }}
                className="block max-w-80 truncate whitespace-nowrap"
              >
                {label.content}
              </motion.span>
            )}
          </AnimatePresence>
        </button>

        <div className="jarvis-panel-rows" inert={!isOpen} aria-hidden={!isOpen}>
          <div className="min-h-0 overflow-hidden">
            <IslandPanel
              key="panel"
              messages={messages}
              isWorking={status === 'working'}
              onSend={submitTask}
              onClearHistory={() => { window.clearTimeout(revealTimer.current); return clearHistory() }}
              onDecide={decide}
              onComposerFocusChange={handleComposerFocusChange}
            />
          </div>
        </div>
      </div>
    </div>
  )
}

function getIslandLabel(
  introPhase: IntroPhase,
  status: string,
  activity: string,
  isOpen: boolean,
  phraseIndex: number,
): IslandLabel | null {
  if (introPhase === 'boot') return null
  if (introPhase === 'greeting') {
    return { key: 'greeting', content: <AnimatedGreeting text={GREETING_TEXT} /> }
  }
  if (status === 'working') return { key: `working-${activity}`, content: activity }
  if (status === 'done') return { key: 'done', content: activity || 'Done' }
  if (status === 'error') return { key: 'error', content: "Can't reach Jarvis" }
  if (isOpen) return { key: 'open', content: 'Jarvis' }

  const phrase = IDLE_PHRASES[phraseIndex]
  return {
    key: `idle-${phraseIndex}`,
    content: <span className={phrase.fontClassName}>{phrase.text}</span>,
  }
}
