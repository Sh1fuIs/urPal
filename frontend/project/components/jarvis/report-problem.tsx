'use client'

import { ExternalLink, Flag, Sparkles } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { library, type UpdateInfo } from '@/lib/jarvis/library'
import { loadPrefs, prefValue, setPrefValue } from '@/lib/jarvis/prefs'
import { cn } from '@/lib/utils'

/** Opens the report panel, from anywhere on the page: `task` picks that task's log instead of the last one. */
export function openReport(task?: string) {
  window.dispatchEvent(new CustomEvent('urpal-report', { detail: task ?? null }))
}

/** What each version's "What's new" card says. It shows once, pointing at the flag in the island's header. */
type NewsStep = { title: string; text: string; page?: string; show?: string }
/** One short card per new feature, shown once after an update. A step with a page has "Show me", which opens it. */
const NEWS: Record<string, NewsStep[]> = {
  '0.9.5': [
    { title: 'Report a problem', text: 'This flag sends a problem to the developer: you read the log first, then GitHub opens with it filled in.' },
    { title: 'Hide the island', text: 'It now hides over full-screen games and videos. Or turn on Hide until I need it, and push the mouse to the top edge to call it back.',
      page: 'island', show: 'Show me' },
    { title: 'Update now', text: 'When a new version is out, Update now downloads it from GitHub, checks it, and installs it for you.' },
    { title: 'Your settings stay', text: 'Quiet island, Move aside and where you pinned the island now stay the same after restarts and updates.' },
  ],
}
const SEEN = 'urpal-seen-news'

/** The small flag in the open island's header, plus the one-time "What's new" card pointing at it. */
export function ReportButton({ className }: { className?: string }) {
  const button = useRef<HTMLButtonElement>(null)
  const [version, setVersion] = useState<string | null>(null)
  const [seen, setSeen] = useState<string | null>(null)
  const [spot, setSpot] = useState<{ top: number; right: number } | null>(null)
  const [step, setStep] = useState(0)
  useEffect(() => {
    library<UpdateInfo>('update_check').then(info => setVersion(info.current)).catch(() => {})
    const read = () => setSeen(prefValue(SEEN) ?? '')
    void loadPrefs().then(read)
    window.addEventListener('urpal-prefs', read)
    return () => window.removeEventListener('urpal-prefs', read)
  }, [])
  const news = version && seen !== null && seen !== version ? NEWS[version] : undefined
  const current = news ? Math.min(step, news.length - 1) : 0
  useLayoutEffect(() => {
    if (!news || !button.current) return
    const place = () => {
      const box = button.current?.getBoundingClientRect()
      if (box) setSpot({ top: box.bottom + 12, right: Math.max(8, window.innerWidth - box.right - 14) })
    }
    place()
    const timer = window.setInterval(place, 300)  // the island grows and moves; the card follows the flag
    return () => window.clearInterval(timer)
  }, [news])
  return (
    <>
      <button ref={button} type="button" aria-label="Report a problem" title="Report a problem" onClick={() => openReport()}
        className={cn('grid size-8 shrink-0 place-items-center rounded-full text-white/65 transition-colors hover:bg-white/10 hover:text-white',
          'focus-visible:outline-2 focus-visible:outline-[#a5adff]', news && 'text-[#ffc46b] ring-2 ring-[#ffc46b]/60', className)}>
        <Flag className="size-4" strokeWidth={2.4} aria-hidden="true" />
      </button>
      {news && spot && createPortal(
        // An open <dialog> is part of the island's clickable area (see Launcher.cs).
        <dialog open aria-labelledby="news-title" style={{ top: spot.top, right: spot.right, left: 'auto' }}
          className="pointer-events-auto fixed z-50 m-0 w-[330px] border-0 bg-transparent p-0 text-white animate-in fade-in slide-in-from-top-2 duration-300">
          {/* The point of the card, under the flag. */}
          <span aria-hidden="true" className="absolute -top-[7px] right-[22px] size-3.5 rotate-45 border-t-[1.5px] border-l-[1.5px] border-[#ffd166]/40 bg-black" />
          <div className="rounded-[22px] border-[1.5px] border-[#ffd166]/40 bg-black p-4 shadow-[0_12px_32px_-8px_rgba(0,0,0,0.6)]">
            <p className="flex items-center gap-1.5 text-[11px] font-extrabold tracking-wide text-[#ffd166] uppercase">
              <Sparkles className="size-3.5" strokeWidth={2.6} aria-hidden="true" />
              New in urPal {version}
            </p>
            <h2 id="news-title" className="mt-1 text-[15px] font-extrabold">{news[current].title}</h2>
            <p className="mt-1 text-[13px] font-semibold leading-snug text-white/75">{news[current].text}</p>
            <div className="mt-3 flex items-center gap-2">
              <span className="mr-auto flex gap-1" aria-label={`${current + 1} of ${news.length}`}>
                {news.map((item, index) => (
                  <span key={item.title} className={cn('size-1.5 rounded-full', index === current ? 'bg-[#ffd166]' : 'bg-white/25')} />
                ))}
              </span>
              {news[current].page && (
                <button type="button" onClick={() => {
                  setPrefValue(SEEN, version)
                  window.dispatchEvent(new CustomEvent('urpal-open-page', { detail: news[current].page }))
                }}
                  className="rounded-full border border-white/25 px-3.5 py-1.5 text-sm font-extrabold text-white hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-white">
                  {news[current].show}
                </button>
              )}
              <button type="button" onClick={() => (current + 1 < news.length ? setStep(current + 1) : setPrefValue(SEEN, version))}
                className="rounded-full bg-[#a5adff] px-4 py-1.5 text-sm font-extrabold text-[#0b0b10] hover:bg-[#c4c9ff] focus-visible:outline-2 focus-visible:outline-white">
                {current + 1 < news.length ? 'Next' : 'Got it'}
              </button>
            </div>
          </div>
        </dialog>,
        document.body,
      )}
    </>
  )
}

/** Report a problem: what went wrong, and the task's log, which the person can read, edit or leave out. urPal
 *  sends nothing itself: GitHub opens in the browser with it filled in, and the person presses Submit there. */
export function ReportPanel({ task, onClose }: { task: string | null; onClose: () => void }) {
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
  const field = 'w-full rounded-2xl border border-white/15 bg-white/[.06] px-3 py-2 text-white placeholder:text-white/35 focus:border-[#a5adff] focus:outline-none'
  return (
    <div className="urpal-page px-5 pb-5">
      <h2 className="flex items-center gap-2 text-[15px] font-extrabold">
        <Flag className="size-4 text-[#ffc46b]" strokeWidth={2.4} aria-hidden="true" /> Report a problem
      </h2>
      {state === 'sent' ? (
        <div className="mt-3 text-sm font-semibold text-white/75">
          <p>GitHub is open in your browser with your report filled in. Check it, then press <b className="text-white">Submit new issue</b>.</p>
          <button type="button" onClick={onClose} className="mt-3 rounded-full bg-white/10 px-4 py-1.5 text-sm font-bold hover:bg-white/20">Done</button>
        </div>
      ) : (
        <>
          <label className="mt-3 block text-xs font-bold text-white/65" htmlFor="report-what">What went wrong?</label>
          <textarea id="report-what" rows={2} value={what} onChange={event => setWhat(event.target.value)} maxLength={1500}
            placeholder="It opened YouTube but didn't play the video" className={cn(field, 'mt-1 resize-none text-sm font-semibold')} />
          <label className="mt-3 flex items-center gap-2 text-sm font-bold">
            <input type="checkbox" checked={include} disabled={!log} onChange={event => setInclude(event.target.checked)} className="size-4 accent-[#a5adff]" />
            {task ? 'Include the log of this task' : 'Include the log of my last task'}
          </label>
          {state === 'loading' ? <p className="mt-2 text-xs font-semibold text-white/50">Reading the log…</p>
            : !log ? <p className="mt-2 text-xs font-semibold text-white/50">There's no task log yet.</p>
              : include && (
                <textarea aria-label="Log to include" rows={7} value={log} onChange={event => setLog(event.target.value)} spellCheck={false}
                  className={cn(field, 'mt-2 resize-none font-mono text-[11.5px] leading-relaxed')} />
              )}
          <p className="mt-2 text-xs font-semibold text-[#ffc46b]">
            This goes on a public GitHub page. Your user folder, emails, long numbers and keys are already hidden; edit or delete anything else first.
          </p>
          {state === 'error' && <p className="mt-2 text-xs font-semibold text-[#ff8a8a]">The browser didn't open. Try again.</p>}
          <div className="mt-3 flex justify-end gap-2">
            <button type="button" onClick={onClose} className="rounded-full bg-white/10 px-4 py-1.5 text-sm font-bold hover:bg-white/20">Cancel</button>
            <button type="button" onClick={() => void open()} disabled={state === 'loading'}
              className="flex items-center gap-1.5 rounded-full bg-[#a5adff] px-4 py-1.5 text-sm font-extrabold text-[#0b0b10] hover:bg-[#c4c9ff] disabled:opacity-50">
              Open on GitHub <ExternalLink className="size-3.5" strokeWidth={2.6} aria-hidden="true" />
            </button>
          </div>
        </>
      )}
    </div>
  )
}
