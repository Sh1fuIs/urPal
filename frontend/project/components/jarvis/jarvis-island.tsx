'use client'

import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { useAway } from '@/lib/jarvis/away'
import { VOICE_PROMPT } from '@/lib/jarvis/backend'
import type { JarvisMessage } from '@/lib/jarvis/contract'
import { library } from '@/lib/jarvis/library'
import { postToLauncher, usePref } from '@/lib/jarvis/launcher'
import { useFastLook } from '@/lib/jarvis/looks'
import { useMainWindow } from '@/lib/jarvis/pages'
import { loadPrefs, prefValue, setPrefValue } from '@/lib/jarvis/prefs'
import { useQuota } from '@/lib/jarvis/quota'
import { useDive } from '@/lib/jarvis/use-dive'
import { useJarvis } from '@/lib/jarvis/use-jarvis'
import { CHROME_ASKED, CHROME_OK, ChromeConnect, chromeAskDue, lookForChrome } from './chrome-connect'
import { FAST_OK, FastConsent, FastIsland } from './fast-mode'
import { EAR_SHOWN, earWanted, newsDue, type EarNow } from '@/lib/jarvis/ear'
import { UpdatePopup, useUpdate } from './update-popup'
import { VOICE_INTRO, voiceIntroDue } from './voice-intro'
import { useWakeWord } from '@/lib/jarvis/wake'

/** After the start: before Chrome is looked for and an update is mentioned. */
const SETTLED_MS = 2950
const IDLE_CLOSE_DELAY_MS = 10_000
/** After the pointer leaves the island while something is open in it (the report). */
const LEAVE_CLOSE_DELAY_MS = 2_500
/** After Approve, the card shows "Approved" for this long before the island goes on with the task. */
const APPROVED_HOLD_MS = 700
/** After OK on the sharing card, how long the bolts zip across the small island before its prompt box shows. */
const LOADING_MS = 1400
/** After the Connect Chrome card has gone, before the voice introduction comes up. */
const VOICE_INTRO_DELAY_MS = 700

const NO_MESSAGES: JarvisMessage[] = []
const nothing = () => {}
const notAsked = async () => {}

/** urPal's small orange island (fast-mode.tsx) at the top of the screen, and the cards that come up in its place or under it. */
export function JarvisIsland() {
  const { status, activity, step, messages, send, decide, stop, stopping, pendingApproval, steps, voice, agents } = useJarvis()
  // What is shared was agreed to (FastConsent); the card is up.
  const [agreed, setAgreed] = usePref(FAST_OK, false)
  const [asking, setAsking] = useState(false)
  const card = asking && !agreed
  const [look] = useFastLook()
  // Then: Connect Chrome, until it's connected or skipped on this version.
  const [chromeAsk, setChromeAsk] = useState(false)
  const chromeChecked = useRef(false)
  // After that: what voice mode does (voice-intro.tsx), until it was used or put off.
  const [chromeKnown, setChromeKnown] = useState(false)
  const [voiceIntro, setVoiceIntro] = useState(false)
  const voiceShown = useRef(false)
  const [loading, setLoading] = useState(false)
  const [settled, setSettled] = useState(false)
  // Something in the island is open and wants to be seen: a card that waits, or the report.
  const [isOpen, setIsOpen] = useState(false)
  const quota = useQuota(`${status}-${steps.length}`)
  const update = useUpdate()
  const closeTimer = useRef<number | undefined>(undefined)
  const inside = useRef(false)
  const asksRef = useRef(false)
  asksRef.current = asking
  const messagesRef = useRef(messages)
  messagesRef.current = messages

  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(true), SETTLED_MS)
    return () => { window.clearTimeout(timer); window.clearTimeout(closeTimer.current) }
  }, [])

  const keepOpen = () => window.clearTimeout(closeTimer.current)

  function openIsland() {
    keepOpen()
    setIsOpen(true)
  }

  function closeIsland() {
    keepOpen()
    setIsOpen(false)
  }

  // Once Approve is clicked, the task carries on.
  async function decideAndClose(id: string, decision: 'run' | 'cancel' | 'trust') {
    const received = await decide(id, decision)
    if (!received || decision === 'cancel') return
    keepOpen()
    closeTimer.current = window.setTimeout(() => {
      // Stay open if another card came up meanwhile.
      if (!messagesRef.current.some(message => message.approval && !message.approval.decision && message.approval.id !== id)) closeIsland()
    }, APPROVED_HOLD_MS)
  }

  // A card waiting for an answer must be visible.
  const pendingRef = useRef(false)
  pendingRef.current = pendingApproval
  useEffect(() => { if (pendingApproval) openIsland() }, [pendingApproval])

  function closeWhenIdle(delay = IDLE_CLOSE_DELAY_MS) {
    if (inside.current || pendingRef.current || asksRef.current) return
    // Typing in the report keeps it open.
    const active = document.activeElement
    if (active && active.closest('.urpal-region') && active.matches('input, textarea, select')) return
    keepOpen()
    closeTimer.current = window.setTimeout(closeIsland, delay)
  }

  function agree() {
    setAsking(false)
    setAgreed(true)
    closeIsland()
    setLoading(true)
    window.setTimeout(() => setLoading(false), LOADING_MS)
  }

  // The first start: what is shared comes before anything else.
  useEffect(() => {
    let live = true
    void loadPrefs().then(() => { if (live && prefValue(FAST_OK) !== 'on') setAsking(true) })
    return () => { live = false }
  }, [])

  // The voice shortcut (Ctrl+Alt+M, ApprovalKeys.cs, from any app): voice mode on, or off again.
  const voiceKey = useRef(() => {})
  voiceKey.current = () => {
    if (voice) return void stop()
    if (status === 'working' || pendingApproval) return
    if (!agreed) return setAsking(true)
    void send(VOICE_PROMPT, undefined, 'voice')
  }
  useEffect(() => {
    const pressed = (event: Event) => { if ((event as CustomEvent).detail === 'voice') voiceKey.current() }
    window.addEventListener('urpal-approval-key', pressed)
    return () => window.removeEventListener('urpal-approval-key', pressed)
  }, [])

  // "Hey Pal" (backend/wake.py): only ever turns it on.
  useWakeWord(agreed && !voice && status !== 'working' && !pendingApproval, () => { if (!voice) voiceKey.current() })

  // The main window (app/window) asks for its requests, its Undo and voice mode here.
  useMainWindow({ agreed, status, activity: step || activity, voice: voice !== null, waiting: pendingApproval, stopping, answers: messages.filter(message => message.role !== 'user' && !message.progress && !message.approval).length }, settled,
    { ask: (prompt, undo) => void send(prompt, undefined, true, undo), voice: () => voiceKey.current(), stop: () => void stop() })

  // Once after the update the main window comes to the front with what's new in it (window/recommend.tsx, news.tsx). Somebody new gets to know the island first.
  useEffect(() => {
    if (agreed && settled) void loadPrefs().then(async () => {
      if (voiceIntroDue(prefValue)) return
      const ear = await library<EarNow>('ear')
      if (prefValue(EAR_SHOWN) !== 'on' && earWanted(ear) || newsDue(ear)) postToLauncher('window open')
    }).catch(() => {})
  }, [agreed, settled])

  // Connect Chrome: once the sharing card was agreed to (just now, or before) and the bolts are gone. Shown again after an
  // update only if it was skipped and Chrome still isn't connected, or when Chrome runs an old copy of the extension.
  const version = update?.current
  useEffect(() => {
    if (!agreed || loading || !version || !settled || chromeChecked.current) return
    chromeChecked.current = true
    void loadPrefs().then(() => {
      const known = prefValue(CHROME_OK) === 'on'
      if (known || !chromeAskDue(prefValue, version, false)) setChromeKnown(true) // the voice introduction doesn't wait for Chrome
      if (chromeAskDue(prefValue, version, false)) void lookForChrome(known, chromeIsOk, () => setChromeAsk(true)).finally(() => setChromeKnown(true))
    })
  }, [agreed, loading, version, settled])

  function chromeIsOk() {
    setChromeAsk(false)
    if (prefValue(CHROME_OK) !== 'on') setPrefValue(CHROME_OK, 'on')
  }

  function skipChrome() {
    setChromeAsk(false)
    if (version) setPrefValue(CHROME_ASKED, version)
  }

  useEffect(() => {
    if (!chromeKnown || chromeAsk || loading || status !== 'idle' || voiceShown.current || !voiceIntroDue(prefValue)) return
    const timer = window.setTimeout(() => { voiceShown.current = true; setVoiceIntro(true) }, VOICE_INTRO_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [chromeKnown, chromeAsk, loading, status])
  const skipVoice = useCallback(() => {
    setVoiceIntro(false)
    setPrefValue(VOICE_INTRO, String(Number(prefValue(VOICE_INTRO) || 0) + 1))
  }, [])
  // Voice mode is on, by the mic or the shortcut: they know it now. A typed request puts the introduction off.
  const voiceOn = voice !== null
  useEffect(() => {
    if (voiceOn && prefValue(VOICE_INTRO) !== 'done') {
      setVoiceIntro(false)
      setPrefValue(VOICE_INTRO, 'done')
    } else if (voiceIntro && status !== 'idle') skipVoice()
  }, [voiceOn, voiceIntro, status, skipVoice])

  const [hovered, setHovered] = useState(false)
  // Report a problem: undefined = closed, null = the last task's log, text = that task's (from "Report this" or the tray).
  const [reportTask, setReportTask] = useState<string | null | undefined>(undefined)
  useEffect(() => { if (!isOpen) setReportTask(undefined) }, [isOpen])
  useEffect(() => {
    const report = (event: Event) => { setReportTask((event as CustomEvent).detail ?? null); openIsland() }
    // urPal was started once more, or picked in the tray (Launcher.cs).
    const show = () => { if (!agreed) setAsking(true); openIsland() }
    window.addEventListener('urpal-report', report)
    window.addEventListener('urpal-open-page', show)
    return () => { window.removeEventListener('urpal-report', report); window.removeEventListener('urpal-open-page', show) }
  })

  // A click anywhere outside the island closes what's open in it (the launcher sees the click: it passes through to the app
  // under it, so the page can't). Not while a card waits for an answer.
  const outside = useRef(() => {})
  outside.current = () => { if (isOpen && !pendingRef.current) closeIsland() }
  useEffect(() => {
    const listener = () => outside.current()
    window.addEventListener('urpal-outside', listener)
    return () => window.removeEventListener('urpal-outside', listener)
  }, [])

  const mover = useRef<HTMLDivElement>(null)
  useDive(mover, { on: true, look, working: status === 'working', asking: !!pendingApproval })

  function pointerEnters() {
    inside.current = true
    setHovered(true)
    keepOpen()
  }

  function pointerLeaves() {
    inside.current = false
    setHovered(false)
    closeWhenIdle(LEAVE_CLOSE_DELAY_MS)
  }

  // Out of sight over a full-screen app.
  const away = useAway({ open: isOpen || card, hovered, needsYou: !!pendingApproval, working: status === 'working', intro: !settled })

  return (
    <div className="pointer-events-none fixed inset-x-0 top-0 z-50 flex justify-center px-3">
      <UpdatePopup update={update} look={look} visible={agreed && settled && status === 'idle' && !chromeAsk && !loading && !hovered && !voiceIntro && !isOpen && !away} />
      <div ref={mover} className="relative flex flex-col items-center" onPointerEnter={pointerEnters} onPointerLeave={pointerLeaves}
        onKeyDown={(event: KeyboardEvent) => { if (event.key === 'Escape') closeIsland() }}>
        <div className="urpal-region pointer-events-auto relative" data-away={away || undefined} style={card || chromeAsk ? { borderRadius: 26 } : undefined}>
          {card ? (
            <FastConsent look={look} onCancel={() => setAsking(false)} onContinue={agree} />
          ) : !agreed ? (
            // Cancel was pressed: only the orb is left, and it does nothing but bring the card back.
            <div role="button" tabIndex={0} aria-label="Start urPal" title="Start urPal" className="cursor-pointer rounded-[24px] outline-none focus-visible:ring-2 focus-visible:ring-white"
              onClick={() => setAsking(true)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); setAsking(true) } }}>
              <div inert className="pointer-events-none">
                <FastIsland look={look} loading={false} status="idle" activity="" stopping={false} messages={NO_MESSAGES} quota={null} reportTask={undefined}
                  onReportClose={nothing} onSend={nothing} onVoice={nothing} voice={null} onStop={nothing} onDecide={notAsked} />
              </div>
            </div>
          ) : chromeAsk && status === 'idle' ? (
            <ChromeConnect look={look} onSkip={skipChrome} onDone={chromeIsOk} frame={mover} />
          ) : (
            <FastIsland look={look} loading={loading} status={status} activity={activity} step={step} stopping={stopping} messages={messages}
              quota={quota} reportTask={reportTask} onReportClose={() => setReportTask(undefined)} onSkipVoice={voiceIntro ? skipVoice : undefined}
              onSend={prompt => void send(prompt, undefined, true)} onVoice={() => void send(VOICE_PROMPT, undefined, 'voice')} voice={voice} agents={agents} onStop={() => void stop()} onDecide={decideAndClose} />
          )}
        </div>
      </div>
    </div>
  )
}
