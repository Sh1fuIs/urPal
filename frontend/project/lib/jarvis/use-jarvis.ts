import { useCallback, useEffect, useRef, useState } from 'react'
import { sendPrompt } from './backend'
import { postToLauncher } from './launcher'
import type { JarvisMessage, JarvisStatus, TaskStep } from './contract'
import { library } from './library'
import type { Picture } from './picture-layouts'
import { receipt } from './receipt'
import { stepLabel } from './steps'

const DONE_VISIBLE_MS = 2400
const ERROR_VISIBLE_MS = 4000
// Voice subtitles: what you said stays this long after your last word; an answer stays longer, by its length.
const HEARD_VISIBLE_MS = 5000
const SAID_VISIBLE_MS = 7000
const SAID_LONGEST_MS = 20000
const UNHEARD_MS = 4000  // words shown while they were said go again when none that count came by then
const SAID_LEAST_MS = 700  // "Done" is up at least this long, so it's no flash when they speak at once
const CONNECTION_ERROR_TEXT = "Couldn't reach urPal. Check that the backend is running."
// Status lines a tool sends about itself; they replace its step's generic text ("Researching" → "Researching · …").
const TOOL_STATUS = /^(Opening|Sending in|Finding|Typing into|Scrolling|Looking at|Researching|Reading|Checking the newest upload|Running PowerShell|Running Python|Changing files)/

let nextMessageId = 0

/** The one status that comes up in the bubble: nothing works until the user changes it. */
const NEEDS_THE_USER = /^Mic is muted/
const SAID_MAX = 600  // letters sent to the bubble: more than it ever shows

/** Into Fast urPal's bubble (Buddy.cs): its answers, and what the user has to know meanwhile ('talk'). Ordinary steps aren't said
 *  there; only agents show their own updates. */
function say(text: string, kind: 'answer' | 'note' = 'answer') {
  postToLauncher(`buddy say ${kind} ${text.replace(/\s+/g, ' ').trim().slice(0, SAID_MAX)}`)
}

export function useJarvis() {
  const [status, setStatus] = useState<JarvisStatus>('idle')
  const [activity, setActivity] = useState('')
  // What it does right now, as its cursor says ("Clicking Save").
  const [step, setStep] = useState('')
  const [messages, setMessages] = useState<JarvisMessage[]>([])
  // Voice mode (Fast urPal, live_mode.py): what was heard and said last, for the subtitles; null when it's off.
  const [voice, setVoice] = useState<{ heard: string; said: string; done?: boolean; speaking?: boolean } | null>(null)
  const voiceTurn = useRef(0)
  const saidAt = useRef(0)
  const unheard = useRef<number | undefined>(undefined), counted = useRef('')  // words shown while they were said and that nothing confirms yet; the last ones that count
  const answerUp = useRef(false)  // voice mode: the bubble may still show the last answer
  // Fast urPal's drawing for the last answer (picture-card.tsx). It's asked for once the answer is up, so nothing waits for it.
  const [picture, setPicture] = useState<{ picture: Picture; high: boolean } | null>(null)
  const pictureFor = useRef(0)
  const asked = useRef('')
  const answersHigh = useRef(false)  // after the agents the answer comes up right under the island ("buddy place")
  const wipe = useCallback(() => {
    pictureFor.current += 1
    setPicture(null)
  }, [])
  const draw = useCallback((reply: string) => {
    wipe()
    const answer = pictureFor.current, high = answersHigh.current
    library<{ picture: Picture | null }>('picture', { ask: asked.current.slice(0, 1500), reply: reply.slice(0, 3000) })
      .then(got => {
        if (!got.picture || answer !== pictureFor.current) return
        postToLauncher('buddy receipt away')  // one thing in the middle at a time
        setPicture({ picture: got.picture, high })
      })
      .catch(() => {})
  }, [wipe])
  // How many agents work side by side right now: the pill under the island (fast-mode.tsx).
  const [agents, setAgents] = useState(0)
  // The subtitles go away after a moment; any new word starts the wait again.
  useEffect(() => {
    if (!voice || (!voice.heard && !voice.said && !voice.speaking)) return
    const visible = voice.said ? Math.min(SAID_LONGEST_MS, SAID_VISIBLE_MS + voice.said.length * 40) : HEARD_VISIBLE_MS
    const timer = window.setTimeout(() => setVoice(current => current && { heard: '', said: '' }), visible)
    return () => window.clearTimeout(timer)
  }, [voice])
  const [steps, setSteps] = useState<TaskStep[]>([])
  // Stop was pressed and the task hasn't ended yet.
  const [stopping, setStopping] = useState(false)
  const requestRef = useRef<AbortController | null>(null)
  const resetTimerRef = useRef<number | undefined>(undefined)

  const appendMessage = useCallback((role: JarvisMessage['role'], text: string, help?: JarvisMessage['help'],
    extra?: Partial<JarvisMessage>) => {
    nextMessageId += 1
    const id = nextMessageId
    setMessages(current => [...current, { id, role, text, help, at: Date.now(), ...extra }])
  }, [])

  const settleStatus = useCallback((settled: 'done' | 'error', visibleMs: number) => {
    setStatus(settled)
    window.clearTimeout(resetTimerRef.current)
    resetTimerRef.current = window.setTimeout(() => setStatus('idle'), visibleMs)
  }, [])

  const send = useCallback(
    async (prompt: string, questionId?: string, fast: boolean | 'voice' = false, undo?: number) => {
      requestRef.current?.abort()
      const controller = new AbortController()
      requestRef.current = controller

      window.clearTimeout(resetTimerRef.current)
      wipe()
      asked.current = prompt
      answersHigh.current = false
      // Voice mode: each spoken task becomes its own message once it's heard.
      if (fast === 'voice') {
        voiceTurn.current = 0
        setVoice({ heard: '', said: '' })
      } else {
        setVoice(null)
        appendMessage('user', prompt)
      }
      setActivity('Listening')
      setStep('')
      setStatus('working')
      setStopping(false)
      setAgents(0)
      setSteps([])
      postToLauncher('buddy work')  // the buddy leaves your cursor and shows where urPal acts
      receipt.began(fast === 'voice' ? '' : prompt, fast === 'voice')

      let completed = false
      let hasSettled = false
      try {
        for await (const event of sendPrompt(prompt, controller.signal, questionId, fast, undo)) {
          if (controller.signal.aborted) return

          if (event.type === 'hearing') {
            // Shown while it's being said. When no words that count follow (a TV, somebody else), it goes again.
            window.clearTimeout(unheard.current)
            unheard.current = window.setTimeout(() => setVoice(current => current && { ...current, heard: counted.current }), UNHEARD_MS)
            setVoice({ heard: event.text, said: '' })
            continue
          }
          if (event.type === 'heard') {
            window.clearTimeout(unheard.current)
            counted.current = event.caption ?? event.text
            const words = event.text
            const turn = event.turn ?? 1
            setVoice({ heard: event.caption ?? words, said: '' })
            asked.current = words
            receipt.heard(words, turn)
            if (answerUp.current && !event.faint) {
              answerUp.current = false
              postToLauncher('buddy hush')  // they're talking: the last answer is out of the way
              wipe()
            }
            if (turn !== voiceTurn.current) {
              voiceTurn.current = turn
              appendMessage('user', words)
            } else {
              setMessages(current => {
                const at = current.findLastIndex(message => message.role === 'user')
                return at < 0 ? current : current.map((message, index) => index === at ? { ...message, text: words } : message)
              })
            }
            continue
          }
          if (event.type === 'level') {
            // Straight to the water (koi-pond.ts): up to 10 a second, too many to redraw the island for.
            window.dispatchEvent(new CustomEvent('urpal-voice-level', { detail: event.value }))
            continue
          }
          if (event.type === 'speaking') {
            // They're talking again: "Done" goes off the water. urPal's own bubble keeps the answer until their words are there, in case it was only a cough.
            const at = saidAt.current
            window.setTimeout(() => {
              if (at === saidAt.current) setVoice(current => current?.said ? { heard: '', said: '', speaking: true } : current)
            }, Math.max(0, at + SAID_LEAST_MS - Date.now()))
            continue
          }
          if (event.type === 'said') {
            const words = event.text
            saidAt.current = Date.now()
            setAgents(0)
            appendMessage('jarvis', words)
            say(words)
            receipt.said(words)
            answerUp.current = true
            draw(words)
            setVoice(current => ({ heard: current?.heard ?? '', said: words, done: event.done }))
            continue
          }
          if (event.type === 'talk') {
            appendMessage('jarvis', event.text, undefined, { progress: 'note' })
            say(event.text, 'note')
            continue
          }
          if (event.type === 'pointer') {
            if (event.act) postToLauncher(`buddy act ${event.act}`)
            if (event.act === 'done' || event.act === 'over') {
              setStep('')
              receipt.ended(event.act === 'done')
              continue
            }
            if (event.label) setStep(event.label)
            const at = typeof event.x === 'number' && typeof event.y === 'number' ? `${Math.round(event.x)} ${Math.round(event.y)}` : '- -'
            postToLauncher(`buddy point ${at} ${event.label.replace(/[\r\n]+/g, ' ').slice(0, 80)}`)
            if (at !== '- -') window.dispatchEvent(new CustomEvent('urpal-pointed', { detail: { x: event.x, y: event.y } }))
            continue
          }
          if (event.type === 'did') {
            window.dispatchEvent(new CustomEvent('urpal-did', { detail: event.who ?? 0 }))  // the koi darts off (fish-view.tsx)
            receipt.did(event.step, event.who)
            continue
          }
          if (event.type === 'answer_saved' || event.type === 'answered') {
            setMessages(current => current.map(message => {
              const fix = message.help?.fix
              if (fix?.kind === 'create_tool' && fix.requestId === event.id && event.type === 'answered') {
                return { ...message, help: undefined }
              }
              if ((fix?.kind === 'connection' || fix?.kind === 'send') && fix.requestId === event.id && event.type === 'answered') {
                return { ...message, text: 'Discord send request submitted', help: undefined }
              }
              if (!message.help || fix?.kind !== 'clarify' || fix.id !== event.id) return message
              if (event.type === 'answered') return { ...message, text: 'Clarification answered', help: undefined }
              return { ...message, help: { ...message.help, fix: { ...fix, savedAnswer: prompt } } }
            }))
          } else if (event.type === 'approval') {
            wipe()
            nextMessageId += 1
            const approval = { id: event.id, action: event.action, title: event.title, detail: event.detail,
              explanation: event.explanation, confirm: event.confirm || 'Run', changes: event.changes, risk: event.risk,
              trust_folder: event.trust_folder, voice: event.voice, click: event.click }
            setMessages(current => [...current, { id: nextMessageId, role: 'jarvis', text: event.explanation, approval, at: Date.now() }])
          } else if (event.type === 'undo') {
            const undoEvent = event
            setMessages(current => {
              if (undoEvent.approval && current.some(message => message.approval?.id === undoEvent.approval)) {
                return current.map(message => message.approval?.id === undoEvent.approval
                  ? { ...message, approval: { ...message.approval, undo: undoEvent.id } } : message)
              }
              // Files on Autopilot: no card was shown, so show the applied changes with their Undo button now.
              nextMessageId += 1
              const approval = { id: `undo-${undoEvent.id}`, action: 'files', title: undoEvent.title, detail: '',
                explanation: undoEvent.explanation, confirm: 'Apply', changes: undoEvent.changes,
                decision: 'run' as const, undo: undoEvent.id }
              return [...current, { id: nextMessageId, role: 'jarvis', text: undoEvent.explanation, approval, at: Date.now() }]
            })
          } else if (event.type === 'approval_heard') {
            setMessages(current => current.map(message =>
              message.approval?.id === event.id ? { ...message, approval: { ...message.approval, heard: event.text } } : message))
          } else if (event.type === 'approval_result') {
            // The card is answered: "Waiting for your approval" no longer says what's happening.
            setActivity(current => /^Waiting for your approval/.test(current) ? (event.decision === 'cancel' || event.decision === 'timeout' ? 'Cancelled' : 'Working') : current)
            setMessages(current => current.map(message =>
              message.approval?.id === event.id
                ? { ...message, approval: { ...message.approval, decision: event.decision } }
                : message))
          } else if (event.type === 'step') {
            const step = { tool: event.tool, target: event.target ?? '' }
            setSteps(current => [...current, step])
            appendMessage('jarvis', stepLabel(step), undefined, { progress: 'step', ...step })
          } else if (event.type === 'status') {
            // With agents at work below, urPal's own bubble is up by the island.
            if (event.agents !== undefined) {
              answersHigh.current = event.agents > 0
              postToLauncher(`buddy place ${event.agents > 0 ? 'top' : 'middle'}`)
            }
            if (event.agents !== undefined || event.joined) setAgents(event.joined ? 0 : event.agents ?? 0)  // gone before the answer comes up there
            if (NEEDS_THE_USER.test(event.label)) say(event.label)
            else postToLauncher(`buddy doing ${event.label.replace(/\s+/g, ' ').slice(0, 80)}`)
            setActivity(event.label)
            setStep(event.label)
            if (event.help) {
              appendMessage('jarvis', event.label, event.help)
            } else if (/^Waiting for your approval/.test(event.label)) {
              // The approval card in the task card already says so.
            } else if (TOOL_STATUS.test(event.label)) {
              const label = event.label
              setMessages(current => {
                // Every tool sends a step before it runs, so its own status line belongs to the newest step.
                const index = current.findLastIndex(message => message.progress === 'step' || message.role === 'user')
                const last = current[index]
                if (last?.progress === 'step' && !last.merged) {
                  return current.map((message, i) => i === index ? { ...message, text: label, merged: true } : message)
                }
                nextMessageId += 1
                const tool = last?.progress === 'step' ? { tool: last.tool, target: last.target } : {}
                return [...current, { id: nextMessageId, role: 'jarvis', text: label, at: Date.now(), progress: 'step', merged: true, ...tool }]
              })
            } else {
              appendMessage('jarvis', event.label, undefined, { progress: 'note' })
            }
          } else if (event.type === 'reply') {
            appendMessage('jarvis', event.text)
            say(event.text)
            if (fast) draw(event.text)
            receipt.said(event.text)
          } else if (event.type === 'done') {
            setActivity(event.label ?? 'Done')
            hasSettled = true
            completed = event.completed === true
            settleStatus('done', completed ? 3600 : DONE_VISIBLE_MS)
          } else {
            hasSettled = true
            appendMessage('error', event.message)
            say(event.message)
            settleStatus('error', ERROR_VISIBLE_MS)
          }
        }

        if (!hasSettled) throw new Error('Stream interrupted')
        return completed
      } catch {
        if (controller.signal.aborted) return
        appendMessage('error', CONNECTION_ERROR_TEXT)
        say(CONNECTION_ERROR_TEXT)
        settleStatus('error', ERROR_VISIBLE_MS)
      } finally {
        if (requestRef.current === controller) {
          postToLauncher('buddy idle')  // back to your cursor
          setAgents(0)
          setVoice(null)
          setStopping(false)  // it has stopped: the main window went on saying "Stopping" until the next task
        }
      }
    },
    [appendMessage, settleStatus, draw, wipe],
  )

  useEffect(
    () => () => {
      requestRef.current?.abort()
      window.clearTimeout(resetTimerRef.current)
    },
    [],
  )

  // The Undo on the receipt (Receipt.cs). Its answer is one more message, so the main window's list is read again.
  useEffect(() => {
    const pressed = () => void receipt.undo((prompt, id) => void send(prompt, undefined, true, id)).then(came => {
      if (!came) return
      appendMessage('jarvis', came)
      say(came)
    })
    window.addEventListener('urpal-undo', pressed)
    return () => window.removeEventListener('urpal-undo', pressed)
  }, [send, appendMessage])

  /** Sends Run, Cancel or Trust this folder for an approval card; true once urPal has the choice. */
  const decide = useCallback(async (id: string, decision: 'run' | 'cancel' | 'trust') => {
    try {
      const response = await fetch('/approve', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, decision }),
      })
      if (!response.ok) throw new Error()
      return true
    } catch {
      appendMessage('error', 'urPal could not receive your choice. Please try again.')
      return false
    }
  }, [appendMessage])

  /** The Stop button: ends the running task at once. The task's own stream then brings its "Stopped" reply. */
  const stop = useCallback(async () => {
    setStopping(true)
    setActivity('Stopping')
    try {
      const response = await fetch('/stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      if (!response.ok) throw new Error()
    } catch {
      setStopping(false)
      appendMessage('error', 'urPal could not stop the task. Please try again.')
    }
  }, [appendMessage])

  const pendingApproval = messages.some(message => message.approval && !message.approval.decision)

  return { status, activity, step, messages, send, decide, stop, stopping, pendingApproval, steps, voice, agents, picture, wipePicture: wipe }
}
