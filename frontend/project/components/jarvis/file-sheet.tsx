import { ChevronLeft, ChevronRight, FilePen, FilePlus2, FileText, FileX2, Files, ShieldCheck, Undo2, X, type LucideIcon } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useMemo, useState, type KeyboardEvent } from 'react'
import type { Approval, FileChange, JarvisMessage } from '@/lib/jarvis/contract'
import { cn } from '@/lib/utils'
import { approvalKeysHint, useApprovalKeys } from '@/lib/jarvis/approval-keys'
import { Wordmark } from './wordmark'

type Side = 'old' | 'new'
type Decide = (id: string, decision: 'run' | 'cancel') => Promise<void>

const KIND: Record<FileChange['action'], { label: string; icon: LucideIcon; color: string; verb: string }> = {
  create: { label: 'New', icon: FilePlus2, color: '#6ee7a8', verb: 'Create' },
  edit: { label: 'Edit', icon: FilePen, color: '#ffc46b', verb: 'Edit' },
  delete: { label: 'Delete', icon: FileX2, color: '#ff8a8a', verb: 'Delete' },
}

function headline(changes: FileChange[]) {
  const actions = new Set(changes.map(change => change.action))
  const count = `${changes.length} ${changes.length === 1 ? 'file' : 'files'}`
  return actions.size === 1 ? `${KIND[changes[0].action].verb} ${count}` : `Change ${count}`
}

function counts(changes: FileChange[]) {
  return (['create', 'edit', 'delete'] as const)
    .map(action => [action, changes.filter(change => change.action === action).length] as const)
    .filter(([, count]) => count > 0)
    .map(([action, count]) => `${count} ${action === 'create' ? 'new' : action === 'edit' ? 'edited' : 'deleted'}`)
    .join(' · ')
}

/**
 * The file changes urPal wants to make, as a sheet that slides up over the Home chat (like an iPhone
 * purchase sheet). Every file is listed; edits show Old / New, and any file with text can be opened.
 */
export function FileSheet({ approval, onDecide, onClose }: { approval: Approval; onDecide: Decide; onClose: () => void }) {
  const changes = approval.changes ?? []
  const [viewing, setViewing] = useState<{ change: FileChange; side: Side } | null>(null)
  const [sending, setSending] = useState(false)
  // Buttons wake up after a moment, so a click meant for something else as the sheet appears can't approve it.
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    const timer = window.setTimeout(() => setArmed(true), 1000)
    return () => window.clearTimeout(timer)
  }, [])

  async function choose(decision: 'run' | 'cancel') {
    setSending(true)
    await onDecide(approval.id, decision)
    setSending(false)
  }
  // Deleting a file is never approved with a key: it needs a click.
  const risky = !!approval.risk || changes.some(change => change.action === 'delete')
  const keys = useApprovalKeys(armed && !sending && !approval.decision, risky, decision => void choose(decision))
  const keysHint = approvalKeysHint(keys, risky)

  function handleKey(event: KeyboardEvent) {
    if (event.key !== 'Escape') return
    event.stopPropagation()
    if (viewing) setViewing(null)
    else onClose()
  }

  return (
    <div className="absolute inset-0 z-30" onKeyDown={handleKey}>
      <motion.div className="absolute inset-0 bg-black/60 backdrop-blur-[2px]" aria-hidden="true"
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
      {/* Lying on its side, in two panes like a dual-screen phone: the request on the left, the files on the right. */}
      <motion.section role="dialog" aria-modal="true" aria-labelledby="file-sheet-title"
        initial={{ y: '105%' }} animate={{ y: 0 }} exit={{ y: '105%' }}
        transition={{ type: 'spring', stiffness: 380, damping: 36 }}
        className="absolute inset-x-2 bottom-2 flex h-[min(380px,calc(100%-1rem))] overflow-hidden rounded-[30px] bg-[#1c1c1f] text-white shadow-[0_-12px_40px_rgba(0,0,0,0.6)] ring-1 ring-white/10">

        <div className="flex w-[260px] shrink-0 flex-col p-4">
          <div className="flex items-center justify-between">
            <button type="button" onClick={onClose} aria-label="Close (decide later)" title="Close (decide later)"
              className="grid size-9 place-items-center rounded-full bg-white/10 text-white hover:bg-white/20 focus-visible:outline-2 focus-visible:outline-[#a5adff]">
              <X className="size-[18px]" strokeWidth={2.6} aria-hidden="true" />
            </button>
            <Wordmark className="text-[17px] font-extrabold" />
            <span className="size-9" aria-hidden="true" />
          </div>
          <div className="sheet-scroll flex min-h-0 flex-1 flex-col items-center overflow-y-auto pt-3 text-center">
            <span className="grid size-14 shrink-0 place-items-center rounded-[16px] bg-gradient-to-br from-[#a5adff] to-[#6b74e8] shadow-[0_8px_24px_-6px_rgba(165,173,255,0.6)]">
              <Files className="size-7 text-[#0b0b10]" strokeWidth={2.2} aria-hidden="true" />
            </span>
            <h2 id="file-sheet-title" className="mt-2.5 text-[19px] font-extrabold">{headline(changes)}</h2>
            <p className="mt-0.5 text-[13px] leading-snug font-semibold text-white/65">{approval.explanation}</p>
            <p className="mt-1 text-xs font-bold text-white/45">{counts(changes)}</p>
          </div>
          <div className="mt-3 flex shrink-0 gap-2">
            <button type="button" disabled={sending} onClick={() => void choose('cancel')}
              className="flex-1 rounded-2xl bg-white/10 py-2.5 text-[15px] font-extrabold text-[#ff8a8a] hover:bg-white/15 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-white">
              Cancel
            </button>
            <button type="button" disabled={sending || !armed} onClick={() => void choose('run')}
              className="flex-1 rounded-2xl border-[1.5px] border-[#6ee7a8] py-2.5 text-[15px] font-extrabold text-[#6ee7a8] transition-colors hover:bg-[#6ee7a8]/12 disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-white">
              {approval.confirm || 'Apply'}
            </button>
          </div>
          {keysHint && <p className="mt-1.5 shrink-0 text-center text-[11px] font-semibold text-white/45">{keysHint}</p>}
        </div>

        {/* The hinge between the two screens. */}
        <span className="my-4 w-1.5 shrink-0 rounded-full bg-gradient-to-b from-white/5 via-white/15 to-white/5" aria-hidden="true" />

        <div className="flex min-w-0 flex-1 flex-col py-3 pr-3 pl-2">
          {viewing ? (
            <Viewer change={viewing.change} side={viewing.side} onSide={side => setViewing({ change: viewing.change, side })}
              onBack={() => setViewing(null)} />
          ) : (
            <>
              <p className="shrink-0 px-1.5 pb-2 text-xs font-extrabold tracking-wide text-white/50 uppercase">Files</p>
              <ul className="sheet-scroll min-h-0 flex-1 overflow-y-auto rounded-2xl bg-white/[0.07]">
                {changes.map(change => (
                  <ChangeRow key={change.id} change={change} onView={side => setViewing({ change, side })} />
                ))}
              </ul>
              <p className="flex shrink-0 items-center gap-2 px-1.5 pt-2.5 text-xs font-semibold text-white/55">
                <ShieldCheck className="size-4 shrink-0 text-[#6ee7a8]" strokeWidth={2.4} aria-hidden="true" />
                Edited files are backed up first. Deleted files go to the Recycle Bin.
              </p>
            </>
          )}
        </div>
      </motion.section>
    </div>
  )
}

function ChangeRow({ change, onView }: { change: FileChange; onView: (side: Side) => void }) {
  const kind = KIND[change.action]
  const Icon = kind.icon
  const viewable: Side | null = change.action === 'create' ? 'new' : change.old !== undefined ? 'old' : null
  const body = (
    <>
      <span className="grid size-9 shrink-0 place-items-center rounded-xl" style={{ background: `${kind.color}22`, color: kind.color }}>
        <Icon className="size-[18px]" strokeWidth={2.3} aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1 text-left">
        <span className="block truncate text-[15px] font-extrabold">{change.name}</span>
        <span className="block truncate text-xs font-semibold text-white/55" title={change.path}>{change.place}</span>
      </span>
    </>
  )
  return (
    <li className="border-b border-white/10 last-of-type:border-b-0">
      <div className="flex items-center gap-3 px-3.5 py-3">
        {change.action === 'edit' || !viewable ? (
          <div className="flex min-w-0 flex-1 items-center gap-3">{body}</div>
        ) : (
          <button type="button" onClick={() => onView(viewable)} aria-label={`View ${change.name}`}
            className="-m-1 flex min-w-0 flex-1 items-center gap-3 rounded-xl p-1 hover:bg-white/5 focus-visible:outline-2 focus-visible:outline-[#a5adff]">
            {body}
          </button>
        )}
        <span className="shrink-0 rounded-full px-2.5 py-1 text-xs font-extrabold" style={{ background: `${kind.color}1f`, color: kind.color }}>
          {kind.label}
        </span>
      </div>
      {change.action === 'edit' && (
        // Before and after, side by side: Old / New. Each opens that version of the file.
        <div className="-mt-1 flex items-center gap-2 px-3.5 pb-3 pl-[62px]">
          <VersionChip label="Old" tone="#ff8a8a" onClick={() => onView('old')} />
          <span className="text-sm font-bold text-white/35" aria-hidden="true">/</span>
          <VersionChip label="New" tone="#6ee7a8" onClick={() => onView('new')} />
        </div>
      )}
    </li>
  )
}

function VersionChip({ label, tone, onClick }: { label: string; tone: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick}
      className="flex flex-1 items-center justify-between gap-1 rounded-xl bg-white/[0.06] px-3 py-1.5 text-[13px] font-extrabold ring-1 ring-white/10 hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-[#a5adff]">
      <span className="flex items-center gap-1.5">
        <span className="size-2 rounded-full" style={{ background: tone }} aria-hidden="true" />
        {label}
      </span>
      <ChevronRight className="size-3.5 text-white/45" strokeWidth={2.6} aria-hidden="true" />
    </button>
  )
}

function Viewer({ change, side, onSide, onBack }: { change: FileChange; side: Side; onSide: (side: Side) => void; onBack: () => void }) {
  const text = change[side]
  const cut = side === 'old' ? change.old_cut : change.new_cut
  const marks = useMemo(() => (change.action === 'edit' ? lineMarks(change.old ?? '', change.new ?? '') : null), [change])
  const lines = (text ?? '').replace(/\r\n/g, '\n').split('\n')
  const changed = marks ? (side === 'old' ? marks.removed : marks.added) : null
  const tone = side === 'old' ? '#ff8a8a' : '#6ee7a8'
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 items-center gap-2 pb-1.5">
        <button type="button" onClick={onBack} autoFocus
          className="flex items-center gap-0.5 rounded-full py-1.5 pr-3 pl-1.5 text-[15px] font-bold text-[#a5adff] hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-[#a5adff]">
          <ChevronLeft className="size-5" strokeWidth={2.6} aria-hidden="true" /> Back
        </button>
        <div className="min-w-0 flex-1 text-center">
          <p className="truncate text-[15px] font-extrabold">{change.name}</p>
        </div>
        {change.action === 'edit' ? (
          <div className="flex shrink-0 rounded-full bg-white/10 p-0.5" role="group" aria-label="Version">
            {(['old', 'new'] as const).map(option => (
              <button key={option} type="button" onClick={() => onSide(option)} aria-pressed={side === option}
                className={cn('rounded-full px-3 py-1 text-xs font-extrabold', side === option ? 'bg-white text-black' : 'text-white/70 hover:text-white')}>
                {option === 'old' ? 'Old' : 'New'}
              </button>
            ))}
          </div>
        ) : <span className="w-[72px] shrink-0" aria-hidden="true" />}
      </div>
      <p className="shrink-0 truncate px-1.5 pb-2 font-mono text-[11px] text-white/45" title={change.path}>{change.path}</p>
      <div className="sheet-scroll min-h-0 flex-1 overflow-auto rounded-2xl bg-black/50 py-2 ring-1 ring-white/10">
        {text === undefined ? (
          <p className="px-4 py-6 text-center text-sm font-semibold text-white/55">
            No preview: this isn't a plain text file ({size(change.size)}).
          </p>
        ) : (
          <pre className="font-mono text-xs leading-relaxed">
            {lines.map((line, index) => {
              const hit = changed?.has(index)
              return (
                <div key={index} className="flex" style={hit ? { background: `${tone}1f` } : undefined}>
                  <span className="w-10 shrink-0 pr-2 text-right text-white/30 select-none">{index + 1}</span>
                  <span className="w-3 shrink-0 select-none" style={{ color: tone }}>{hit ? (side === 'old' ? '−' : '+') : ''}</span>
                  <span className="pr-3 whitespace-pre-wrap break-all text-white/90">{line || ' '}</span>
                </div>
              )
            })}
          </pre>
        )}
        {cut && <p className="px-4 pt-2 text-xs font-semibold text-white/50">Only the start of the file is shown.</p>}
      </div>
    </div>
  )
}

function size(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** Which lines differ between two texts: removed (old line numbers) and added (new line numbers). */
function lineMarks(oldText: string, newText: string) {
  const a = oldText.replace(/\r\n/g, '\n').split('\n')
  const b = newText.replace(/\r\n/g, '\n').split('\n')
  let start = 0
  while (start < a.length && start < b.length && a[start] === b[start]) start++
  let endA = a.length, endB = b.length
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) { endA--; endB-- }
  const removed = new Set<number>(), added = new Set<number>()
  const n = endA - start, m = endB - start
  if (n * m > 1_500_000) {               // too big to compare line by line: mark the whole changed middle
    for (let i = start; i < endA; i++) removed.add(i)
    for (let j = start; j < endB; j++) added.add(j)
    return { removed, added }
  }
  // Longest common subsequence of the middle lines; whatever isn't in it was removed or added.
  const table = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1))
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--)
      table[i][j] = a[start + i] === b[start + j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1])
  let i = 0, j = 0
  while (i < n && j < m) {
    if (a[start + i] === b[start + j]) { i++; j++ }
    else if (table[i + 1][j] >= table[i][j + 1]) removed.add(start + i++)
    else added.add(start + j++)
  }
  while (i < n) removed.add(start + i++)
  while (j < m) added.add(start + j++)
  return { removed, added }
}

const DECISION = { run: 'Applied', cancel: 'Cancelled · nothing was changed', timeout: 'Timed out · nothing was changed' } as const

type UndoResult = { path: string; ok: boolean; done: string }

/** Asks urPal to put the applied changes back. Only files still exactly as urPal left them are touched. */
function UndoButton({ id }: { id: string }) {
  const [state, setState] = useState<'ready' | 'working' | 'done' | 'failed'>('ready')
  const [report, setReport] = useState<UndoResult[]>([])
  async function undo() {
    setState('working')
    try {
      const response = await fetch('/undo', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id }) })
      if (!response.ok) throw new Error()
      const data = await response.json() as { report: UndoResult[] }
      setReport(data.report)
      setState('done')
    } catch {
      setState('failed')
    }
  }
  if (state === 'done') {
    const kept = report.filter(item => !item.ok)
    return (
      <div className="mt-2 text-xs font-semibold">
        <p className={kept.length ? 'text-[#ffc46b]' : 'text-emerald-300'}>
          {kept.length ? `Undone, except ${kept.length} file${kept.length === 1 ? '' : 's'} changed since` : 'Undone · everything is back as it was'}
        </p>
        {kept.map(item => <p key={item.path} className="mt-0.5 truncate text-white/55">{item.path.split(/[\\/]/).pop()}: {item.done}</p>)}
      </div>
    )
  }
  return (
    <div className="mt-2 flex items-center gap-2">
      <button type="button" disabled={state === 'working'} onClick={() => void undo()}
        className="flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5 text-xs font-bold text-white hover:bg-white/20 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-white">
        <Undo2 aria-hidden="true" className="size-3.5" /> {state === 'working' ? 'Undoing…' : 'Undo'}
      </button>
      {state === 'failed' && <span className="text-xs text-white/55">Nothing left to undo, or urPal was restarted.</span>}
    </div>
  )
}

/** The file approval inside the task card: a short summary, with a button to open the sheet while it waits. */
export function FileApprovalCard({ message, onReview }: { message: JarvisMessage; onReview: () => void }) {
  const approval = message.approval!
  const changes = approval.changes ?? []
  const decided = approval.decision
  return (
    <div className="w-full rounded-2xl bg-white/[0.07] p-3 ring-1 ring-[#a5adff]/25">
      <p className="text-[15px] leading-snug text-white">{approval.explanation}</p>
      <ul className="mt-2 flex flex-col gap-1">
        {changes.slice(0, 4).map(change => {
          const kind = KIND[change.action]
          const Icon = kind.icon ?? FileText
          return (
            <li key={change.id} className="flex items-center gap-2 text-[13px] font-semibold text-white/80">
              <Icon className="size-3.5 shrink-0" style={{ color: kind.color }} strokeWidth={2.5} aria-hidden="true" />
              <span className="truncate">{change.name}</span>
              <span className="ml-auto shrink-0 text-[11px] font-bold" style={{ color: kind.color }}>{kind.label}</span>
            </li>
          )
        })}
        {changes.length > 4 && <li className="text-xs font-semibold text-white/50">and {changes.length - 4} more</li>}
      </ul>
      {decided ? (
        <>
          <p className={cn('mt-2 text-xs font-semibold', decided === 'run' ? 'text-emerald-300' : 'text-white/55')}>
            {approval.id.startsWith('undo-') ? 'Applied on Autopilot' : DECISION[decided]}
          </p>
          {decided === 'run' && approval.undo && <UndoButton id={approval.undo} />}
        </>
      ) : (
        <button type="button" onClick={onReview}
          className="mt-3 rounded-full bg-[#a5adff] px-4 py-2 text-sm font-extrabold text-[#0b0b10] hover:bg-[#c4c9ff] focus-visible:outline-2 focus-visible:outline-white">
          Review changes
        </button>
      )}
    </div>
  )
}
