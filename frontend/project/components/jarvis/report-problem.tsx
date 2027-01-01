'use client'

import { ExternalLink } from 'lucide-react'
import { useEffect, useState } from 'react'
import { library } from '@/lib/jarvis/library'
import { cn } from '@/lib/utils'

/** Opens the report panel, from anywhere on the page: `task` picks that task's log instead of the last one. */
export function openReport(task?: string) {
  window.dispatchEvent(new CustomEvent('urpal-report', { detail: task ?? null }))
}

/** Report a problem: what went wrong, and the task's log, which the person can read, edit or leave out. urPal
 *  sends nothing itself: GitHub opens in the browser with it filled in, and the person presses Submit there. */
export function useReport(task: string | null) {
  const [what, setWhat] = useState('')
  const [log, setLog] = useState('')
  const [include, setInclude] = useState(true)
  const [state, setState] = useState<'loading' | 'ready' | 'sent' | 'error'>('loading')
  useEffect(() => {
    library<{ log: string }>('report_log', task ? { task } : {})
      .then(({ log }) => { setLog(log); setInclude(!!log); setState('ready') })
      .catch(() => setState('ready'))
  }, [task])
  async function open() {
    try {
      await library('report_problem', { what, log: include ? log : '' })
      setState('sent')
    } catch {
      setState('error')
    }
  }
  return { what, setWhat, log, setLog, include, setInclude, state, open }
}

/** On the small island, in its own colours: the log stays folded until it's wanted. */
export function FastReport({ task, onClose }: { task: string | null; onClose: () => void }) {
  const { what, setWhat, log, setLog, include, setInclude, state, open } = useReport(task)
  const [reading, setReading] = useState(false)
  const field = 'fast-input block w-full resize-none rounded-2xl bg-[var(--fast-veil)] px-3.5 py-2.5 font-medium outline-none'
  if (state === 'sent') return (
    <div className="pr-4 pb-4 pl-[52px] text-[13.5px] leading-snug font-medium">
      <p className="pt-[14px]">GitHub is open in your browser with your report filled in. Check it, then press <b>Submit new issue</b>.</p>
      <button type="button" onClick={onClose} className="fast-button mt-3 rounded-full px-4 py-1.5 font-semibold">Done</button>
    </div>
  )
  return (
    <div className="px-4 pb-3.5 text-[13.5px] font-medium">
      <label htmlFor="report-what" className="block pl-9 text-[15px] leading-[48px] font-semibold">What went wrong?</label>
      <textarea id="report-what" autoFocus rows={2} value={what} onChange={event => setWhat(event.target.value)} maxLength={1500}
        placeholder="Tell us in your own words" className={cn(field, 'text-[14px] leading-snug')} />
      <div className="mt-2.5 flex h-6 items-center justify-between gap-2">
        {state === 'loading' ? <span>Reading the log…</span> : !log ? <span>There’s no task log yet.</span> : (<>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={include} onChange={event => setInclude(event.target.checked)} className="size-4 accent-[var(--fast-btn)]" />
            {task ? 'With the log of this task' : 'With the log of my last task'}
          </label>
          {include && <button type="button" onClick={() => setReading(!reading)} aria-expanded={reading} className="rounded-full bg-[var(--fast-veil)] px-3 py-1 text-[12.5px] font-semibold hover:brightness-90">
            {reading ? 'Hide it' : 'Read it'}</button>}
        </>)}
      </div>
      {include && log && reading && <textarea aria-label="Log to include" rows={7} value={log} onChange={event => setLog(event.target.value)} spellCheck={false}
        className={cn(field, 'mt-2 font-mono text-[11.5px] leading-relaxed')} />}
      <p className="mt-2 text-[12px] leading-snug text-[var(--fast-soft)]">
        This goes on a public GitHub page. Your user folder, emails, long numbers and keys are already hidden; read the rest first.</p>
      {state === 'error' && <p className="mt-1.5 text-[12.5px] font-bold">The browser didn’t open. Try again.</p>}
      <div className="mt-3 flex justify-end gap-1.5 text-[14px] font-semibold">
        <button type="button" onClick={onClose} className="rounded-full px-4 py-1.5 hover:bg-[var(--fast-veil)]">Never mind</button>
        <button type="button" onClick={() => void open()} disabled={state === 'loading'} className="fast-button flex items-center gap-1.5 rounded-full px-4 py-1.5 disabled:opacity-50">
          Open on GitHub <ExternalLink aria-hidden="true" className="size-3.5" strokeWidth={2.6} /></button>
      </div>
    </div>
  )
}

