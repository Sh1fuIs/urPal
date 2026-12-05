'use client'

import { StepFix } from './step-fix'
import { ArrowUp, Play, Send, X } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import type { JarvisMessage } from '@/lib/jarvis/contract'
import { cn } from '@/lib/utils'

type IslandPanelProps = {
  messages: JarvisMessage[]
  isWorking: boolean
  onClearHistory: () => Promise<void>
  onSend: (text: string, questionId?: string) => void
  onComposerFocusChange: (isFocused: boolean) => void
  onDecide: (id: string, decision: 'run' | 'cancel') => Promise<void>
}

const DECISION_LABEL = { run: 'Approved', cancel: 'Cancelled', timeout: 'Timed out · nothing was done' } as const
const CODE_ACTIONS = new Set(['powershell', 'python', 'keys'])
const MESSAGE_ACTIONS = new Set(['whatsapp', 'gmail'])

function ApprovalCard({ message, onDecide }: { message: JarvisMessage; onDecide: IslandPanelProps['onDecide'] }) {
  const [sending, setSending] = useState(false)
  // Buttons wake up after a moment, so a click meant for something else as the card appears can't approve it.
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    const timer = window.setTimeout(() => setArmed(true), 1000)
    return () => window.clearTimeout(timer)
  }, [])
  const approval = message.approval!
  const decided = approval.decision
  const isCode = CODE_ACTIONS.has(approval.action)
  async function choose(decision: 'run' | 'cancel') {
    setSending(true)
    await onDecide(approval.id, decision)
    setSending(false)
  }
  return (
    <div className="w-full rounded-2xl bg-white/[0.07] p-3 ring-1 ring-sky-300/25">
      <p className="text-[15px] leading-snug text-white">{approval.explanation}</p>
      <p className="mt-2 text-[11px] font-semibold tracking-wide text-sky-200/80 uppercase">
        {approval.title}
      </p>
      <pre className={cn('mt-1 max-h-40 overflow-auto rounded-xl bg-black/60 px-3 py-2 whitespace-pre-wrap text-sky-100',
        isCode ? 'font-mono text-xs leading-relaxed' : 'font-sans text-sm leading-snug')}>{approval.detail}</pre>
      {decided ? (
        <p className={cn('mt-2 text-xs', decided === 'run' ? 'text-emerald-300' : 'text-white/55')}>{DECISION_LABEL[decided]}</p>
      ) : (
        <div className="mt-3 flex gap-2">
          <button type="button" disabled={sending || !armed} onClick={() => void choose('run')}
            className="flex items-center gap-1.5 rounded-full bg-sky-300 px-4 py-2 text-sm font-semibold text-zinc-950 hover:bg-sky-200 disabled:opacity-50">
            {MESSAGE_ACTIONS.has(approval.action) ? <Send aria-hidden="true" className="size-3.5" /> : <Play aria-hidden="true" className="size-3.5" />} {approval.confirm}
          </button>
          <button type="button" disabled={sending} onClick={() => void choose('cancel')}
            className="rounded-full bg-white/10 px-4 py-2 text-sm font-medium text-white hover:bg-white/20 disabled:opacity-50">
            Cancel
          </button>
        </div>
      )}
    </div>
  )
}

const BUBBLE_STYLE_BY_ROLE: Record<JarvisMessage['role'], string> = {
  user: 'self-end bg-white text-black',
  jarvis: 'self-start bg-white/10 text-white',
  error: 'self-start bg-rose-500/20 text-rose-200',
}

export function IslandPanel({ messages, isWorking, onSend, onClearHistory, onComposerFocusChange, onDecide }: IslandPanelProps) {
  const [draft, setDraft] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [selected, setSelected] = useState<JarvisMessage | null>(null)
  const continueAfter = useRef<number | null>(null)
  useEffect(() => {
    if (continueAfter.current === null) return
    const next = messages.find(message => message.id > continueAfter.current! && message.help && message.help.fix?.kind !== 'create_tool')
    if (next) {
      continueAfter.current = null
      setSelected(next)
      dialogRef.current?.showModal()
      onComposerFocusChange(true)
    } else if (!isWorking) {
      continueAfter.current = null
    }
  }, [messages, isWorking, onComposerFocusChange])

  const transcriptRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const transcript = transcriptRef.current
    if (transcript) transcript.scrollTop = transcript.scrollHeight
  }, [messages])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = draft.trim()
    if (!text || isWorking) return
    onSend(text)
    setDraft('')
  }

  return (
    <motion.div
      id="jarvis-panel"
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0, transition: { duration: 0.25, delay: 0.08 } }}
      exit={{ opacity: 0, y: -6, transition: { duration: 0.12 } }}
      className="flex flex-col gap-3 px-4 pb-4"
    >
      <button type="button" disabled={isWorking}
        className="self-end rounded-full px-3 py-1 text-xs text-white/65 hover:bg-white/10 hover:text-white focus-visible:outline-sky-300 disabled:opacity-40"
        onClick={() => {
          if (window.confirm('Clear remembered tasks, chat, and pending follow-ups on this PC?')) {
            void onClearHistory()
          }
        }}>
        Clear task history
      </button>
      <div ref={transcriptRef} aria-live="polite" className="flex max-h-96 flex-col gap-2.5 overflow-y-auto">
        {messages.length === 0 ? (
          <p className="px-1 py-2 text-[15px] text-white/60">Ask Jarvis anything. It can research the web and get things done on your PC.</p>
        ) : (
          messages.map(message => message.approval ? (
            <ApprovalCard key={message.id} message={message} onDecide={onDecide} />
          ) : (
            <p
              key={message.id}
              className={cn(
                'max-w-[85%] rounded-2xl px-3.5 py-2.5 text-[15px] leading-snug wrap-break-word whitespace-pre-line',
                BUBBLE_STYLE_BY_ROLE[message.role],
              )}
            >
              {message.text}
              {message.help?.fix?.kind === 'create_tool' ? (
                <button type="button" disabled={isWorking}
                  className="mt-2 block rounded-full bg-sky-200 px-3 py-1.5 font-semibold text-zinc-950 hover:bg-sky-100 disabled:opacity-50"
                  onClick={() => {
                    const fix = message.help?.fix
                    if (fix?.kind === 'create_tool') onSend('Create tool', fix.requestId)
                  }}>Create tool</button>
              ) : message.help && (
                <button
                  type="button"
                  aria-label={`Explain ${message.text}`}
                  aria-haspopup="dialog"
                  className="skip-help-trigger ml-1.5 inline-grid size-6 place-items-center rounded-full bg-sky-300/10 align-middle text-xs font-semibold text-sky-200 ring-1 ring-inset ring-sky-300/40 hover:bg-sky-300/20 focus-visible:outline-2 focus-visible:outline-sky-300"
                  onClick={() => {
                    setSelected(message)
                    dialogRef.current?.showModal()
                    onComposerFocusChange(true)
                  }}
                >?</button>
              )}
            </p>
          ))
        )}
      </div>

      <dialog
        ref={dialogRef}
        aria-labelledby="skip-help-title"
        onClose={() => { setSelected(null); onComposerFocusChange(document.activeElement === inputRef.current) }}
        onKeyDown={event => event.stopPropagation()}
        className="m-auto max-h-[85dvh] w-[min(400px,calc(100vw-2rem))] overflow-y-auto rounded-3xl border border-white/15 bg-zinc-950 p-6 text-white shadow-2xl backdrop:bg-black/55 backdrop:backdrop-blur-sm"
      >
        <div className="mb-5 flex items-center justify-between gap-2">
          <h2 id="skip-help-title" className="text-lg font-semibold">{selected?.help?.fix?.kind === 'clarify' ? 'One more detail' : 'Why this step was skipped'}</h2>
          <button type="button" aria-label="Close explanation" onClick={() => dialogRef.current?.close()}
            className="grid size-8 shrink-0 place-items-center rounded-full bg-white/10 hover:bg-white/20 focus-visible:outline-sky-300">
            <X className="size-4" />
          </button>
        </div>
        {selected?.help && (
          <StepFix key={selected.id} help={selected.help} isWorking={isWorking} onAnswer={(id, answer) => {
            dialogRef.current?.close()
            continueAfter.current = messages[messages.length - 1]?.id ?? 0
            onSend(answer, id)
          }} onEdit={suggestion => {
            const request = messages.slice(0, messages.indexOf(selected)).reverse().find(message => message.role === 'user')
            setDraft(suggestion ?? request?.text ?? '')
            dialogRef.current?.close()
            inputRef.current?.focus()
          }} />
        )}
      </dialog>

      <form
        onSubmit={handleSubmit}
        className={cn('flex', 'items-center gap-2 rounded-full bg-white/10 py-1.5 pr-1.5 pl-5 ring-1 ring-white/10 transition-shadow focus-within:ring-2 focus-within:ring-sky-400')}
      >
        <label htmlFor="jarvis-prompt" className="sr-only">
          Message Jarvis
        </label>
        <input
          ref={inputRef} id="jarvis-prompt"
          value={draft}
          onChange={event => setDraft(event.target.value)}
          onFocus={() => onComposerFocusChange(true)}
          onBlur={() => onComposerFocusChange(false)}
          placeholder="Ask Jarvis…"
          autoComplete="off"
          className="min-w-0 flex-1 bg-transparent py-2 text-[15px] text-white outline-none placeholder:text-white/40"
        />
        <button
          type="submit"
          aria-label="Send message"
          disabled={isWorking || draft.trim() === ''}
          className="flex size-9 shrink-0 items-center justify-center rounded-full bg-white text-black transition-transform hover:scale-105 active:scale-95 disabled:opacity-30 disabled:hover:scale-100"
        >
          <ArrowUp aria-hidden="true" className="size-4" />
        </button>
      </form>
    </motion.div>
  )
}



