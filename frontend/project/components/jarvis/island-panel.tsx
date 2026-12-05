'use client'

import { StepFix } from './step-fix'
import { ArrowUp, X } from 'lucide-react'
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
}

const BUBBLE_STYLE_BY_ROLE: Record<JarvisMessage['role'], string> = {
  user: 'self-end bg-white text-black',
  jarvis: 'self-start bg-white/10 text-white',
  error: 'self-start bg-rose-500/20 text-rose-200',
}

export function IslandPanel({ messages, isWorking, onSend, onClearHistory, onComposerFocusChange }: IslandPanelProps) {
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
      className="flex flex-col gap-3 px-3 pb-3"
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
      <div ref={transcriptRef} aria-live="polite" className="flex max-h-72 flex-col gap-2 overflow-y-auto">
        {messages.length === 0 ? (
          <p className="px-1 py-2 text-sm text-white/60">Ask Jarvis anything.</p>
        ) : (
          messages.map(message => (
            <p
              key={message.id}
              className={cn(
                'max-w-[85%] rounded-2xl px-3 py-2 text-sm leading-snug wrap-break-word',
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
        className={cn('flex', 'items-center gap-2 rounded-full bg-white/10 py-1 pr-1 pl-4 ring-1 ring-white/10 transition-shadow focus-within:ring-2 focus-within:ring-sky-400')}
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
          className="min-w-0 flex-1 bg-transparent py-2 text-sm text-white outline-none placeholder:text-white/40"
        />
        <button
          type="submit"
          aria-label="Send message"
          disabled={isWorking || draft.trim() === ''}
          className="flex size-8 shrink-0 items-center justify-center rounded-full bg-white text-black transition-transform hover:scale-105 active:scale-95 disabled:opacity-30 disabled:hover:scale-100"
        >
          <ArrowUp aria-hidden="true" className="size-4" />
        </button>
      </form>
    </motion.div>
  )
}



