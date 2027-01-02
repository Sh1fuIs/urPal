'use client'

import { TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { JarvisMessage } from '@/lib/jarvis/contract'
import { approvalKeysHint, useApprovalKeys } from '@/lib/jarvis/approval-keys'
import { cn } from '@/lib/utils'

type Decide = (id: string, decision: 'run' | 'cancel' | 'trust') => Promise<void>
const CODE_ACTIONS = new Set(['powershell', 'python', 'keys'])

/** The last part of a folder path ("C:\\Users\\me\\proj" → "proj"). */
function folderName(path: string) {
  return path.split(/[\\/]/).filter(Boolean).pop() || path
}

/** What every approval card does, however it looks: answer once, by button or shortcut. */
function useApproval(message: JarvisMessage, onDecide: Decide) {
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
  const clickOnly = risky || !!approval.final
  const keys = useApprovalKeys(armed && !decided && !sending, clickOnly, decision => void choose(decision))
  const keysHint = approval.heard ? approval.heard : approval.voice ? (risky ? 'Risky: approve with a click, or say no' : approval.click || approval.final ? 'Approve with a click, or say no' : 'You can just say yes or no') : approvalKeysHint(keys, risky, clickOnly)
  return { approval, decided, sending, armed, choose, keysHint }
}

/** Fast urPal's question, in the same white bubble as its updates (Buddy.cs), with the answer's buttons. */
export function ApprovalBubble({ message, onDecide }: { message: JarvisMessage; onDecide: Decide }) {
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
