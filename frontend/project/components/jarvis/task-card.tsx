import {
  Ban, Check, ChevronDown, CircleCheck, Clock, Flag, Hand, LoaderCircle, MessageSquareText, ShieldCheck, Sparkles, TriangleAlert,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import type { JarvisMessage } from '@/lib/jarvis/contract'
import { lookFor } from '@/lib/jarvis/steps'
import { cn } from '@/lib/utils'
import { Branded } from './wordmark'
import { openReport } from './report-problem'

type Row = {
  key: number
  kind: 'step' | 'note' | 'retry' | 'approval'
  text: string
  icon: LucideIcon
  color: string
  message?: JarvisMessage
  /** The approval card for this step (a command to run, a message to send). */
  approval?: JarvisMessage
  count?: number
  transient?: boolean
  narration?: boolean
}

/** One task's progress in the Home chat: a timeline of the apps urPal used, ticked off as it goes. */
export function TaskCard({ entries, start, end, running, failed, request, renderApproval }: {
  /** What was asked: "Report this" picks that task's log. */
  request?: string
  entries: JarvisMessage[]
  start: number
  end?: number
  running: boolean
  failed: boolean
  renderApproval: (message: JarvisMessage) => ReactNode
}) {
  const [open, setOpen] = useState(true)
  const now = useNow(running)
  const { rows, current } = buildRows(entries, running)
  const count = rows.filter(row => !row.transient && row.kind !== 'retry').length
  const elapsed = duration((running ? now : end ?? now) - start)

  const [HeadIcon, headColor, title] = running
    ? [LoaderCircle, '#a5adff', 'Working']
    : failed ? [TriangleAlert, '#ffc46b', `Stopped after ${elapsed}`] : [CircleCheck, '#6ee7a8', `Done in ${elapsed}`]

  return (
    <section className="w-full px-1" aria-label="Task progress">
      <div className="flex items-center gap-2">
        <HeadIcon className={cn('size-[18px] shrink-0', running && 'animate-spin')} style={{ color: headColor }} strokeWidth={2.5} aria-hidden="true" />
        <span className="text-[16px] font-semibold text-white">{title}</span>
        <span className="text-[14px] font-medium text-white/50 tabular-nums">
          {running ? `· ${elapsed}` : `· ${count} ${count === 1 ? 'step' : 'steps'}`}
        </span>
        {failed && !running && (
          <button type="button" onClick={() => openReport(request || undefined)}
            className="ml-auto flex items-center gap-1 rounded-full border border-white/20 px-2.5 py-0.5 text-[12px] font-bold text-white/75 hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-[#a5adff]">
            <Flag className="size-3" strokeWidth={2.6} aria-hidden="true" /> Report this
          </button>
        )}
        <button type="button" onClick={() => setOpen(value => !value)} aria-expanded={open}
          aria-label={open ? 'Hide steps' : 'Show steps'} title={open ? 'Hide steps' : 'Show steps'}
          className={cn(failed && !running ? 'ml-1' : 'ml-auto', 'grid size-7 place-items-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-[#a5adff]')}>
          <ChevronDown className={cn('size-4 transition-transform duration-300', open && 'rotate-180')} strokeWidth={2.5} aria-hidden="true" />
        </button>
      </div>

      <div className={cn('grid transition-[grid-template-rows] duration-300 ease-out', open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]')}>
        <div className="overflow-hidden" inert={!open}>
          <ol className="relative mt-3 flex flex-col gap-2.5">
            {rows.length > 1 && <span className="absolute top-3.5 bottom-3.5 left-[13.5px] w-px bg-white/10" aria-hidden="true" />}
            {rows.map(row => {
              const isCurrent = running && row.key === current
              const Icon = row.icon
              return (
                <li key={row.key} className="relative flex items-start gap-2.5 animate-in fade-in slide-in-from-bottom-1 duration-300">
                  <span className="z-10 grid size-7 shrink-0 place-items-center rounded-[9px]"
                    style={{ background: `linear-gradient(160deg, ${row.color}, ${row.color}99)`, color: '#0b0c10', boxShadow: 'inset 0 1px 0 rgba(255,255,255,.35), 0 3px 8px -3px rgba(0,0,0,.7)' }}>
                    <Icon className="size-4" strokeWidth={2.5} aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    {row.kind !== 'approval' && (
                      <div className="flex min-h-7 items-center gap-2">
                        <span className={cn('min-w-0 flex-1 text-[15px] leading-snug',
                          row.narration ? 'line-clamp-2 font-normal' : 'font-medium',
                          isCurrent ? 'text-white' : 'text-white/70')}>
                          <Branded text={row.kind === 'retry' ? retryText(row.count ?? 1, isCurrent) : row.text} />{isCurrent && '…'}
                        </span>
                        <RowState row={row} isCurrent={isCurrent} />
                      </div>
                    )}
                    {(row.approval ?? (row.kind === 'approval' ? row.message : undefined)) && (
                      <div className={cn(row.kind !== 'approval' && 'mt-1.5')}>{renderApproval((row.approval ?? row.message)!)}</div>
                    )}
                  </div>
                </li>
              )
            })}
          </ol>
        </div>
      </div>
    </section>
  )
}

function RowState({ row, isCurrent }: { row: Row; isCurrent: boolean }) {
  const decision = row.approval?.approval?.decision
  if (row.approval && !decision) {
    return <span className="size-2.5 shrink-0 animate-pulse rounded-full bg-[#ffc46b]" role="img" aria-label="Needs you" />
  }
  if (decision === 'cancel' || decision === 'timeout') {
    return <Ban className="size-4 shrink-0 text-white/45" strokeWidth={2.5} aria-label="Not done" />
  }
  if (isCurrent) return <LoaderCircle className="size-4 shrink-0 animate-spin text-[#a5adff]" strokeWidth={2.5} aria-label="In progress" />
  if (row.kind === 'retry') return null
  return <Check className="size-4 shrink-0 text-[#6ee7a8]" strokeWidth={3} aria-label="Done" />
}

function retryText(count: number, live: boolean) {
  if (live) return count > 1 ? `Gemini is busy, retrying (${count})` : 'Gemini is busy, retrying'
  return count > 1 ? `Gemini was busy · retried ${count}×` : 'Gemini was busy · retried'
}

/** Turns a task's raw updates into rows: one per tool, retries merged, urPal's internal checks summarised. */
function buildRows(entries: JarvisMessage[], running: boolean) {
  const rows: Row[] = []
  let retry: Row | null = null
  let current: number | undefined
  entries.forEach((message, index) => {
    const last = index === entries.length - 1
    const key = message.id
    if (message.approval) {
      // An approval belongs to the step just before it (the command or message it asks about).
      const previous = rows[rows.length - 1]
      if (previous?.kind === 'step' && !previous.approval) {
        previous.approval = message
        if (last) current = previous.key
      } else {
        rows.push({ key, kind: 'approval', text: '', icon: Hand, color: '#ffc46b', message })
      }
      return
    }
    if (message.progress === 'step') {
      const look = lookFor({ tool: message.tool ?? '', target: message.target ?? '' })
      rows.push({ key, kind: 'step', text: message.text, icon: look.icon, color: look.color })
      if (last) current = key
      return
    }
    const text = message.text
    if (/^Gemini is thinking/.test(text)) {
      if (last && running) {
        rows.push({ key, kind: 'note', text: 'Thinking', icon: Sparkles, color: '#a5adff', transient: true })
        current = key
      }
      return
    }
    if (/^Waiting for your approval/.test(text)) return
    if (/^Gemini is busy/.test(text)) {
      if (retry) {
        retry.count = (retry.count ?? 1) + 1
      } else {
        retry = { key, kind: 'retry', text: '', icon: Clock, color: '#ffc46b', count: 1 }
        rows.push(retry)
      }
      if (last) current = retry.key
      return
    }
    if (/^Checking its work/.test(text)) {
      rows.push({ key, kind: 'note', text: 'Double-checking the answer', icon: ShieldCheck, color: '#6ee7a8' })
      if (last) current = key
      return
    }
    rows.push({ key, kind: 'note', text, icon: MessageSquareText, color: '#a5adff', narration: true })
    if (last) current = key
  })
  return { rows, current }
}

function useNow(running: boolean) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running])
  return now
}

function duration(ms: number) {
  const total = Math.max(0, Math.round(ms / 1000))
  return total < 60 ? `${total}s` : `${Math.floor(total / 60)}m ${String(total % 60).padStart(2, '0')}s`
}
