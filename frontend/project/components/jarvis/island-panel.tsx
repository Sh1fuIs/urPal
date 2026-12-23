'use client'

import { FileApprovalCard, FileSheet } from './file-sheet'
import { StepFix } from './step-fix'
import { InfoTip } from './info-tip'
import { TaskCard } from './task-card'
import { SmoothCaret } from './smooth-caret'
import { GlanceCard, QUOTA_LOW, QuotaRing, quotaLeft, quotaTitle, type GlanceItem } from './glance'
import type { Quota } from '@/lib/jarvis/library'
import { lookFor } from '@/lib/jarvis/steps'
import { ArrowUp, Play, Send, TriangleAlert, UserPlus, X, FolderCheck } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import type { JarvisMessage } from '@/lib/jarvis/contract'
import { approvalKeysHint, useApprovalKeys } from '@/lib/jarvis/approval-keys'
import { cn } from '@/lib/utils'
import { Branded, Wordmark } from './wordmark'

type IslandPanelProps = {
  messages: JarvisMessage[]
  isWorking: boolean
  onSend: (text: string, questionId?: string) => void
  onComposerFocusChange: (isFocused: boolean) => void
  onDecide: (id: string, decision: 'run' | 'cancel' | 'trust') => Promise<void>
  /** The file-change sheet opened or closed. */
  onSheetChange?: (open: boolean) => void
  /** Weather, battery and Gemini quota, shown as glass cards while nothing is running. */
  glance: GlanceItem[]
  /** Normal | Fast urPal, under the glance cards on Home. */
  modePill?: ReactNode
  /** Today's Gemini quota, shown beside the prompt box so it's in view during a conversation. */
  quota?: Quota | null
}

/** The prompt box grows with what's typed, up to this many pixels, then scrolls. */
const PROMPT_MAX = 132

const IDEAS = ['Message Mom on WhatsApp', 'Tidy my Downloads folder', "What's the weather this week?"]

const DECISION_LABEL = { run: 'Approved', cancel: 'Cancelled', timeout: 'Timed out · nothing was done' } as const
const CODE_ACTIONS = new Set(['powershell', 'python', 'keys'])
const MESSAGE_ACTIONS = new Set(['whatsapp', 'gmail'])

/** The last part of a folder path ("C:\\Users\\me\\proj" → "proj"). */
function folderName(path: string) {
  return path.split(/[\\/]/).filter(Boolean).pop() || path
}

/** What every approval card does, however it looks: answer once, by button or shortcut. */
function useApproval(message: JarvisMessage, onDecide: IslandPanelProps['onDecide']) {
  const [sending, setSending] = useState(false)
  // Buttons wake up after a moment, so a click meant for something else as the card appears can't approve it.
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    const timer = window.setTimeout(() => setArmed(true), 1000)
    return () => window.clearTimeout(timer)
  }, [])
  const approval = message.approval!
  const decided = approval.decision
  async function choose(decision: 'run' | 'cancel' | 'trust') {
    setSending(true)
    await onDecide(approval.id, decision)
    setSending(false)
  }
  const risky = !!approval.risk
  const keys = useApprovalKeys(armed && !decided && !sending, risky, decision => void choose(decision))
  const keysHint = approval.voice ? (risky ? 'Risky: approve with a click, or say no' : 'You can just say yes or no') : approvalKeysHint(keys, risky)
  return { approval, decided, sending, armed, choose, keysHint }
}

/** Fast urPal's question, in the same white bubble as its updates (Buddy.cs), with the answer's buttons. */
export function ApprovalBubble({ message, onDecide }: { message: JarvisMessage; onDecide: IslandPanelProps['onDecide'] }) {
  const { approval, sending, armed, choose, keysHint } = useApproval(message, onDecide)
  return (
    // A dialog, so the window's shape takes it in (Launcher.cs); never modal and never focused: typing stays where it is.
    <dialog open aria-label="urPal needs your answer" className="fast-ask" onPointerDown={event => event.stopPropagation()}>
      <p className="text-[12px] font-semibold text-black/55">{approval.title}</p>
      {approval.risk && (
        <p className="mt-1 flex items-center gap-1.5 text-[12.5px] font-bold text-[#c4162a]">
          <TriangleAlert aria-hidden="true" className="size-3.5 shrink-0" strokeWidth={2.6} /><span className="min-w-0 flex-1">Risky: {approval.risk}</span>
        </p>
      )}
      <p className="mt-0.5 text-[15px] leading-[1.35] font-semibold">{approval.explanation}</p>
      {approval.detail && approval.detail !== approval.explanation && (
        <pre className={cn('mt-2 max-h-36 overflow-auto rounded-xl bg-black/[0.06] px-3 py-2 whitespace-pre-wrap',
          CODE_ACTIONS.has(approval.action) ? 'font-mono text-[12px] leading-relaxed' : 'font-sans text-[13.5px] leading-snug')}>{approval.detail}</pre>
      )}
      <div className="mt-2.5 flex gap-2">
        <button type="button" disabled={sending || !armed} onClick={() => void choose('run')}
          className="min-w-0 flex-1 truncate rounded-full bg-[#0e0e10] px-4 py-2 text-[13.5px] font-bold text-white hover:bg-black/80 disabled:opacity-45">{approval.confirm}</button>
        <button type="button" disabled={sending} onClick={() => void choose('cancel')}
          className="min-w-0 flex-1 truncate rounded-full bg-black/[0.08] px-4 py-2 text-[13.5px] font-bold hover:bg-black/[0.14] disabled:opacity-45">
          {approval.action === 'contact' ? 'Not now' : approval.action === 'heard' ? 'No' : 'Cancel'}
        </button>
      </div>
      {approval.trust_folder && (<>
        <button type="button" disabled={sending || !armed} onClick={() => void choose('trust')} title={approval.trust_folder}
          className="mt-2 w-full truncate rounded-full bg-[#0f7a45]/12 px-4 py-2 text-[13px] font-bold text-[#0b6237] hover:bg-[#0f7a45]/20 disabled:opacity-45">
          {approval.confirm} and trust {folderName(approval.trust_folder)}
        </button>
        <p className="mt-1.5 text-[11.5px] leading-snug font-medium text-black/55">
          Commands that only work in this folder then run without asking. Deleting, downloading and installing still ask.
        </p>
      </>)}
      {keysHint && <p className="mt-1.5 text-[11.5px] font-medium text-black/55">{keysHint}</p>}
    </dialog>
  )
}

export function ApprovalCard({ message, onDecide }: { message: JarvisMessage; onDecide: IslandPanelProps['onDecide'] }) {
  const { approval, decided, sending, armed, choose, keysHint } = useApproval(message, onDecide)
  const isCode = CODE_ACTIONS.has(approval.action)
  return (
    <div className="glass w-full p-4">
      <p className="flex items-center gap-2 text-[12px] font-semibold tracking-wide text-white/60 uppercase">
        <AppBadge action={approval.action} /><span className="min-w-0 flex-1 truncate">{approval.title}</span>
        {!decided && (
          <InfoTip title="Approval card">
            urPal stopped before doing something you should see first. The button runs exactly what is shown here, once; Cancel
            skips it and urPal carries on without it. Apps you put on Autopilot don&apos;t ask for everyday steps.
          </InfoTip>
        )}
      </p>
      {approval.risk && (
        <p className="mt-2 flex items-center gap-1.5 rounded-lg bg-[#ff5d6c]/15 px-2.5 py-1.5 text-[12px] font-bold text-[#ff8a95] ring-1 ring-[#ff5d6c]/40">
          <TriangleAlert aria-hidden="true" className="size-3.5 shrink-0" />
          <span className="min-w-0 flex-1">Risky · {approval.risk}</span>
        </p>
      )}
      <p className="mt-2 text-[14px] leading-snug text-white">{approval.explanation}</p>
      <pre className={cn('mt-2 max-h-40 overflow-auto rounded-xl bg-black/50 px-3 py-2 whitespace-pre-wrap text-white/90',
        isCode ? 'font-mono text-xs leading-relaxed' : 'font-sans text-sm leading-snug')}>{approval.detail}</pre>
      {decided ? (
        <p className={cn('mt-2 text-xs', decided === 'run' ? 'text-emerald-300' : 'text-white/55')}>{DECISION_LABEL[decided]}</p>
      ) : (
        <div className="mt-3 flex gap-2">
          <button type="button" disabled={sending || !armed} onClick={() => void choose('run')}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-full bg-[#a5adff] px-4 py-2 text-sm font-extrabold text-[#11132a] hover:bg-[#c4c9ff] disabled:opacity-50">
            {MESSAGE_ACTIONS.has(approval.action) ? <Send aria-hidden="true" className="size-3.5" />
              : approval.action === 'contact' ? <UserPlus aria-hidden="true" className="size-3.5" />
              : <Play aria-hidden="true" className="size-3.5" />} {approval.confirm}
          </button>
          <button type="button" disabled={sending} onClick={() => void choose('cancel')}
            className="flex-1 rounded-full bg-white/10 px-4 py-2 text-sm font-bold text-white hover:bg-white/20 disabled:opacity-50">
            {approval.action === 'contact' ? 'Not now' : 'Cancel'}
          </button>
        </div>
      )}
      {!decided && keysHint && <p className="mt-1.5 text-center text-[11px] font-semibold text-white/45">{keysHint}</p>}
      {!decided && approval.trust_folder && (
        <button type="button" disabled={sending || !armed} onClick={() => void choose('trust')} title={approval.trust_folder}
          className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-full bg-[#6ee7a8]/15 px-4 py-2 text-[13px] font-bold text-[#6ee7a8] ring-1 ring-[#6ee7a8]/35 hover:bg-[#6ee7a8]/25 disabled:opacity-50">
          <FolderCheck aria-hidden="true" className="size-3.5 shrink-0" />
          <span className="min-w-0 truncate">{approval.confirm} and trust {folderName(approval.trust_folder)}</span>
        </button>
      )}
      {!decided && approval.trust_folder && (
        <p className="mt-1.5 text-center text-[11.5px] font-medium text-white/45">
          Commands that only work in this folder then run without asking. Deleting, downloading and installing still ask.
        </p>
      )}
    </div>
  )
}

const BADGE_TOOL: Record<string, string> = { whatsapp: 'whatsapp', gmail: 'gmail', powershell: 'run_powershell', python: 'run_python', keys: 'press_keys', contact: 'find_contact' }

/** The app an approval is about, as a small coloured square. */
function AppBadge({ action }: { action: string }) {
  const look = lookFor({ tool: BADGE_TOOL[action] ?? action, target: '' })
  const Icon = look.icon
  return (
    <span className="grid size-[18px] shrink-0 place-items-center rounded-md" style={{ background: look.color }}>
      <Icon className="size-3 text-black/80" strokeWidth={2.6} aria-hidden="true" />
    </span>
  )
}

type ChatItem =
  | { kind: 'message'; message: JarvisMessage }
  | { kind: 'task'; key: number; entries: JarvisMessage[]; start: number; end?: number; failed: boolean; request: string }

/** Each task's progress updates and approval cards become one task card; everything else stays a bubble. */
function groupTasks(messages: JarvisMessage[], isWorking: boolean): ChatItem[] {
  const items: ChatItem[] = []
  let task: Extract<ChatItem, { kind: 'task' }> | null = null
  let started = 0
  let asked = ''
  for (const message of messages) {
    if (message.progress || message.approval) {
      if (!task) {
        task = { kind: 'task', key: message.id, entries: [], start: started || message.at || 0, failed: false, request: asked }
        items.push(task)
      }
      task.entries.push(message)
      continue
    }
    if (task) {
      task.end = message.at
      task.failed = message.role === 'error'
      task = null
    }
    if (message.role === 'user') asked = message.text
    if (message.role === 'user') started = message.at ?? 0
    items.push({ kind: 'message', message })
  }
  if (task && !isWorking) task.end = task.entries[task.entries.length - 1].at
  return items
}

const BUBBLE_STYLE_BY_ROLE: Record<JarvisMessage['role'], string> = {
  user: 'self-end rounded-[18px] bg-white/[0.12] px-3.5 py-2 text-white',
  jarvis: 'self-start px-1 text-white/90',
  error: 'self-start px-1 text-rose-300',
}

export function IslandPanel({ messages, isWorking, onSend, onComposerFocusChange, onDecide, onSheetChange, glance, modePill, quota }: IslandPanelProps) {
  const [draft, setDraft] = useState('')
  const inputRef = useRef<HTMLTextAreaElement>(null)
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
  // A message or command waiting for a click sits beside the checklist, like a card you can't miss.
  const pending = messages.find(message => message.approval && !message.approval.decision && message.approval.action !== 'files')

  // A file-change approval slides up as a sheet as soon as it arrives. Closing it leaves it waiting:
  // "Review changes" in the task card brings it back.
  const [sheetId, setSheetId] = useState<string | null>(null)
  const shownSheets = useRef(new Set<string>())
  const waitingFiles = messages.find(message => message.approval?.action === 'files' && !message.approval.decision)?.approval
  useEffect(() => {
    if (waitingFiles && !shownSheets.current.has(waitingFiles.id)) {
      shownSheets.current.add(waitingFiles.id)
      setSheetId(waitingFiles.id)
    }
  }, [waitingFiles])
  const sheet = waitingFiles && waitingFiles.id === sheetId ? waitingFiles : undefined
  const sheetShown = Boolean(sheet)
  useEffect(() => { onSheetChange?.(sheetShown) }, [sheetShown, onSheetChange])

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

  // Enter sends, Shift+Enter starts a new line (as in most chat apps). Not while an IME is composing a word.
  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  useLayoutEffect(() => {
    const box = inputRef.current
    if (!box) return
    box.style.height = 'auto'
    box.style.height = `${Math.min(box.scrollHeight, PROMPT_MAX)}px`
  }, [draft])
  const multiline = draft.includes('\n') || (inputRef.current?.scrollHeight ?? 0) > 44

  const left = quota ? quotaLeft(quota) : null
  const low = quota && left !== null && left <= QUOTA_LOW

  const bubble = (message: JarvisMessage) => (
            <p
              key={message.id}
              className={cn(
                'max-w-[85%] text-[15.5px] leading-snug wrap-break-word whitespace-pre-line',
                BUBBLE_STYLE_BY_ROLE[message.role],
              )}
            >
              <Branded text={message.text} />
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
  )

  return (
    <motion.div
      id="jarvis-panel"
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0, transition: { duration: 0.25, delay: 0.08 } }}
      exit={{ opacity: 0, y: -6, transition: { duration: 0.12 } }}
      className={cn('relative flex flex-col gap-4 px-6 pb-6', sheet && 'min-h-[400px]')}
    >
      {!isWorking && !pending && (
        <>
          {glance.length > 0 && (
            <div className="flex items-center gap-10 px-1">{glance.map(item => <GlanceCard key={item.kind} item={item} />)}</div>
          )}
          {modePill}
          <div className="flex flex-wrap gap-2">
            {IDEAS.map(idea => (
              <button key={idea} type="button" onClick={() => { setDraft(idea); inputRef.current?.focus() }}
                className="rounded-full bg-white/[0.09] px-3.5 py-1.5 text-[13px] font-medium text-white/80 transition-colors hover:bg-white/[0.16] hover:text-white">{idea}</button>
            ))}
          </div>
        </>
      )}
      <div ref={transcriptRef} aria-live="polite" className={cn('flex flex-col gap-2.5 overflow-y-auto sheet-scroll', isWorking || pending ? 'max-h-[400px]' : 'max-h-56')}>
        {messages.length === 0 ? null : (
          groupTasks(messages, isWorking).map(item => {
            if (item.kind !== 'task') return bubble(item.message)
            const card = (
              <TaskCard key={item.key} entries={item.entries} start={item.start} end={item.end} failed={item.failed} request={item.request}
                running={isWorking && item.end === undefined}
                renderApproval={message => message === pending ? null : message.approval?.action === 'files'
                  ? <FileApprovalCard message={message} onReview={() => setSheetId(message.approval!.id)} />
                  : <ApprovalCard message={message} onDecide={onDecide} />} />
            )
            if (!pending || !item.entries.includes(pending)) return card
            // The waiting card lines up with the bottom of the checklist, beside the newest step (the one it's
            // about), which is where the chat scrolls to; at the top it scrolled out of sight on long tasks.
            return (
              <div key={item.key} className="grid grid-cols-[minmax(0,1fr)_250px] items-end gap-3">
                {card}
                <ApprovalCard message={pending} onDecide={onDecide} />
              </div>
            )
          })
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

      {low && quota && (
        <p role="status" className="mb-2 flex items-start gap-2 px-2 text-[12.5px] font-semibold text-[#facc15]">
          <TriangleAlert aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
          <span>
            Gemini is running low: about {Math.max(0, quota.estimate - quota.requests)} free requests left today (resets {quota.resets}).{' '}
            {quota.backup_ready ? 'Your backup key takes over if it runs out.' : 'A long task may stop partway.'}
          </span>
        </p>
      )}
      <form
        onSubmit={handleSubmit}
        className={cn('flex items-end gap-2 bg-[#1c1e23] py-1.5 pr-1.5 pl-5 shadow-[inset_0_1px_0_rgba(255,255,255,.08)] transition-colors focus-within:bg-[#24272d]',
          multiline ? 'rounded-[22px]' : 'rounded-full')}
      >
        <label htmlFor="jarvis-prompt" className="sr-only">
          Message urPal
        </label>
        <div className="relative min-w-0 flex-1">
          {/* Drawn instead of a placeholder, so the name keeps its wave. */}
          {!draft && (
            <span aria-hidden="true" className="pointer-events-none absolute top-0 left-0 flex h-[38px] items-center truncate text-[15.5px] text-white/45">
              Ask&nbsp;<Wordmark />&nbsp;to do anything on your PC…
            </span>
          )}
          <textarea
            ref={inputRef} id="jarvis-prompt"
            rows={1}
            value={draft}
            onChange={event => setDraft(event.target.value)}
            onKeyDown={handleKeyDown}
            onFocus={() => onComposerFocusChange(true)}
            onBlur={() => onComposerFocusChange(false)}
            autoComplete="off"
            aria-keyshortcuts="Shift+Enter"
            className="relative block max-h-[132px] w-full resize-none bg-transparent py-2 text-[15.5px] leading-[22px] text-white caret-transparent outline-none"
          />
          <SmoothCaret box={inputRef} value={draft} />
        </div>
        {quota && left !== null && (
          <span className="glance relative mb-1 flex h-7 shrink-0 cursor-default items-center gap-1.5 rounded-full px-1.5"
            title={`Gemini left today: ${left}%. ${quotaTitle(quota)}`} aria-label={`Gemini left today: ${left}%`}>
            <span className="relative grid size-[22px] place-items-center" aria-hidden="true"><QuotaRing left={left} /></span>
            <span className={cn('text-[12.5px] font-bold tabular-nums', low ? 'text-[#facc15]' : 'text-white/55')}>{left}%</span>
          </span>
        )}
        <button
          type="submit"
          aria-label="Send message"
          disabled={isWorking || draft.trim() === ''}
          className="flex size-9 shrink-0 items-center justify-center rounded-full bg-[#a5adff] text-[#11132a] transition-transform hover:scale-105 active:scale-95 disabled:opacity-30 disabled:hover:scale-100"
        >
          <ArrowUp aria-hidden="true" className="size-4" />
        </button>
      </form>

      <AnimatePresence>
        {sheet && <FileSheet key={sheet.id} approval={sheet} onDecide={onDecide} onClose={() => setSheetId(null)} />}
      </AnimatePresence>
    </motion.div>
  )
}



