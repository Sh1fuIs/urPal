import { useCallback, useEffect, useRef, useState } from 'react'
import { sendPrompt } from './backend'
import type { JarvisMessage, JarvisStatus, TaskStep } from './contract'

const DONE_VISIBLE_MS = 2400
const ERROR_VISIBLE_MS = 4000
const CONNECTION_ERROR_TEXT = "Couldn't reach Jarvis. Check that the backend is running."

let nextMessageId = 0

export function useJarvis() {
  const [status, setStatus] = useState<JarvisStatus>('idle')
  const [activity, setActivity] = useState('')
  const [messages, setMessages] = useState<JarvisMessage[]>([])
  const [steps, setSteps] = useState<TaskStep[]>([])
  const [startedAt, setStartedAt] = useState(0)
  const [finishedAt, setFinishedAt] = useState(0)
  const requestRef = useRef<AbortController | null>(null)
  const resetTimerRef = useRef<number | undefined>(undefined)

  const appendMessage = useCallback((role: JarvisMessage['role'], text: string, help?: JarvisMessage['help']) => {
    nextMessageId += 1
    const id = nextMessageId
    setMessages(current => [...current, { id, role, text, help }])
  }, [])

  const settleStatus = useCallback((settled: 'done' | 'error', visibleMs: number) => {
    setStatus(settled)
    setFinishedAt(Date.now())
    window.clearTimeout(resetTimerRef.current)
    resetTimerRef.current = window.setTimeout(() => setStatus('idle'), visibleMs)
  }, [])

  const send = useCallback(
    async (prompt: string, questionId?: string) => {
      requestRef.current?.abort()
      const controller = new AbortController()
      requestRef.current = controller

      window.clearTimeout(resetTimerRef.current)
      appendMessage('user', prompt)
      setActivity('Listening')
      setStatus('working')
      setSteps([])
      setStartedAt(Date.now())
      setFinishedAt(0)

      let completed = false
      let hasSettled = false
      try {
        for await (const event of sendPrompt(prompt, controller.signal, questionId)) {
          if (controller.signal.aborted) return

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
            nextMessageId += 1
            const approval = { id: event.id, action: event.action, title: event.title, detail: event.detail,
              explanation: event.explanation, confirm: event.confirm || 'Run' }
            setMessages(current => [...current, { id: nextMessageId, role: 'jarvis', text: event.explanation, approval }])
          } else if (event.type === 'approval_result') {
            setMessages(current => current.map(message =>
              message.approval?.id === event.id
                ? { ...message, approval: { ...message.approval, decision: event.decision } }
                : message))
          } else if (event.type === 'step') {
            setSteps(current => [...current, { tool: event.tool, target: event.target ?? '' }])
          } else if (event.type === 'status') {
            setActivity(event.label)
            appendMessage('jarvis', event.label, event.help)
          } else if (event.type === 'reply') {
            appendMessage('jarvis', event.text)
          } else if (event.type === 'done') {
            setActivity(event.label ?? 'Done')
            hasSettled = true
            completed = event.completed === true
            settleStatus('done', completed ? 3600 : DONE_VISIBLE_MS)
          } else {
            hasSettled = true
            appendMessage('error', event.message)
            settleStatus('error', ERROR_VISIBLE_MS)
          }
        }

        if (!hasSettled) throw new Error('Stream interrupted')
        return completed
      } catch {
        if (controller.signal.aborted) return
        appendMessage('error', CONNECTION_ERROR_TEXT)
        settleStatus('error', ERROR_VISIBLE_MS)
      }
    },
    [appendMessage, settleStatus],
  )

  useEffect(
    () => () => {
      requestRef.current?.abort()
      window.clearTimeout(resetTimerRef.current)
    },
    [],
  )

  async function clearHistory() {
    window.clearTimeout(resetTimerRef.current)
    setSteps([])
    setStartedAt(0)
    setStatus('working')
    setActivity('Clearing task history')
    try {
      const response = await fetch('/history/clear', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
      })
      if (!response.ok) throw new Error()
      setMessages([])
      setActivity('Task history cleared')
      settleStatus('done', DONE_VISIBLE_MS)
    } catch {
      appendMessage('error', 'Could not clear task history. Please try again.')
      settleStatus('error', ERROR_VISIBLE_MS)
    }
  }

  const decide = useCallback(async (id: string, decision: 'run' | 'cancel') => {
    try {
      const response = await fetch('/approve', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, decision }),
      })
      if (!response.ok) throw new Error()
    } catch {
      appendMessage('error', 'Jarvis could not receive your choice. Please try again.')
    }
  }, [appendMessage])

  const pendingApproval = messages.some(message => message.approval && !message.approval.decision)

  return { status, activity, messages, send, clearHistory, decide, pendingApproval, steps, startedAt, finishedAt }
}


