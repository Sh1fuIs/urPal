'use client'

import { Check, Gauge, LoaderCircle } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { library, type CheckupInfo, type CheckupResult, type CheckupState } from '@/lib/jarvis/library'
import { cn } from '@/lib/utils'
import { KeyIcon } from './tile-icons'
import { Branded, Wordmark } from './wordmark'

const SPRING = { type: 'spring', visualDuration: 0.42, bounce: 0.18 } as const
const STATE_TEXT: Record<Exclude<CheckupState, 'ok'>, string> = {
  slow: 'Too slow', busy: 'Busy', quota: 'Out of quota', unavailable: 'Not on your key', key: 'Key refused', offline: 'No connection',
}
const button = 'rounded-full px-4 py-2.5 text-[14px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white disabled:opacity-50'

/** gemini-3.6-flash → Gemini 3.6 Flash, gemini-flash-lite-latest → Gemini Flash Lite (latest). */
export function modelName(model: string) {
  const words = model.replace(/^gemini-/, '').split('-')
  const latest = words[words.length - 1] === 'latest'
  const name = (latest ? words.slice(0, -1) : words).map(word => /^\d/.test(word) ? word : word[0].toUpperCase() + word.slice(1))
  return `Gemini ${name.join(' ')}${latest ? ' (latest)' : ''}`
}

const isLite = (model: string) => model.includes('lite')

/** One line on why the check-up picked the model it did. */
function why(result: CheckupResult) {
  const answered = result.results.filter(row => row.state === 'ok')
  const seconds = (model: string) => answered.find(row => row.model === model)?.seconds ?? 0
  if (result.chosen !== result.fastest) {
    const gap = (seconds(result.chosen) - seconds(result.fastest)).toFixed(1)
    return `Only ${gap} s slower than ${modelName(result.fastest)}, and better at long tasks.`
  }
  if (!isLite(result.chosen)) return 'Fastest, and a full Flash model.'
  const flash = answered.find(row => !isLite(row.model))
  if (flash) return `The full Flash models were over ${result.handicap} s slower, so speed wins this time.`
  return 'No full Flash model answered quickly right now. Run a check-up later to try them again.'
}

/**
 * The key check-up: one real-sized urPal step sent to every Gemini model on the user's key, at the same time; the best mix of
 * fast and capable is used first from then on (the backend scores them, see library.checkup_score). `suggested` is urPal offering it after a slow reply (so the user can say don't ask
 * again); otherwise the user opened it from Settings.
 */
export function KeyCheckup({ suggested, onClose }: { suggested: boolean; onClose: () => void }) {
  const [info, setInfo] = useState<CheckupInfo | null>(null)
  const [phase, setPhase] = useState<'ask' | 'running' | 'done' | 'error'>('ask')
  const [result, setResult] = useState<CheckupResult | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { library<CheckupInfo>('checkup_info').then(setInfo).catch(() => {}) }, [])

  async function run() {
    setPhase('running')
    setError('')
    try {
      setResult(await library<CheckupResult>('checkup'))
      setPhase('done')
    } catch (e) {
      setError((e as Error).message)
      setPhase('error')
    }
  }

  async function never() {
    await library('set_checkup', { on: false }).catch(() => {})
    onClose()
  }

  const requests = info?.requests ?? 7
  const rows = result?.results ?? (info?.models ?? []).map(model => ({ model, state: null, seconds: null }))
  return (
    <motion.div role="dialog" aria-modal="true" aria-labelledby="checkup-title" aria-describedby="checkup-about"
      className="checkup-card w-[400px] max-w-full rounded-[30px] p-6 text-white"
      initial={{ opacity: 0, scale: 0.9, y: 10 }} animate={{ opacity: 1, scale: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.94, transition: { duration: 0.16 } }} transition={SPRING}>
      <div className="flex flex-col items-center text-center">
        <KeyIcon className="size-14 drop-shadow-[0_6px_14px_rgba(0,0,0,.5)]" />
        <h2 id="checkup-title" className="mt-3.5 text-[19px] font-semibold tracking-[-0.01em]">
          {suggested ? 'Key check-up recommended' : 'Key check-up'}
        </h2>
        <p id="checkup-about" className="mt-1.5 text-[14px] leading-snug text-white/65">
          {suggested && 'That reply took a while. '}Finds the Gemini model on your key that&apos;s fast and capable, and
          sets it first. Makes <Wordmark className="font-semibold text-white" /> faster.
        </p>
      </div>

      <AnimatePresence mode="popLayout" initial={false}>
        {phase === 'ask' ? (
          <motion.div key="ask" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
            <div className="mt-5 flex items-start gap-2.5 rounded-2xl bg-white/[0.07] px-3.5 py-3 text-left text-[12.5px] leading-snug text-white/65">
              <Gauge className="mt-px size-4 shrink-0 text-[#a5adff]" strokeWidth={2.4} aria-hidden="true" />
              <span>
                <span className="font-semibold text-white">Costs {requests} requests</span>, one from each model&apos;s
                free daily limit. Each is one real urPal step, so the times match real use. Takes up to {info?.wait ?? 20} seconds.
              </span>
            </div>
            <div className="mt-5 flex gap-2">
              <button type="button" autoFocus onClick={() => void run()} className={cn(button, 'flex-1 bg-white text-black hover:bg-white/85')}>
                Run check-up
              </button>
              <button type="button" onClick={onClose} className={cn(button, 'bg-white/[0.12] hover:bg-white/20')}>Not now</button>
            </div>
            {suggested && (
              <button type="button" onClick={() => void never()}
                className="mx-auto mt-3 block rounded-full px-3 py-1 text-[12.5px] font-medium text-white/50 hover:text-white/85 focus-visible:outline-2 focus-visible:outline-white">
                Don&apos;t ask again
              </button>
            )}
          </motion.div>
        ) : (
          <motion.div key="results" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2 }}>
            {phase !== 'error' && <ul className="mt-5 flex flex-col gap-0.5" aria-live="polite" aria-busy={phase === 'running'}>
              {rows.map(row => {
                const chosen = row.model === result?.chosen
                const fastest = row.model === result?.fastest && !chosen
                return (
                  <motion.li key={row.model} layout transition={SPRING}
                    className={cn('flex items-center gap-3 rounded-xl px-3 py-[7px] text-[13.5px]', chosen && 'bg-white/[0.09]')}>
                    <span className={cn('flex-1 truncate', row.state && row.state !== 'ok' ? 'text-white/45' : 'text-white')}>{modelName(row.model)}</span>
                    {chosen && <span className="rounded-full bg-[#6ee7a8]/15 px-2 py-0.5 text-[11px] font-semibold text-[#6ee7a8]">Picked</span>}
                    {fastest && <span className="rounded-full bg-white/10 px-2 py-0.5 text-[11px] font-semibold text-white/70">Fastest</span>}
                    {!row.state ? (phase === 'running'
                      ? <LoaderCircle className="size-4 animate-spin text-white/40" aria-label="Testing" />
                      : <span className="text-white/35">–</span>)
                      : row.state === 'ok'
                        ? <span className="w-12 text-right font-medium tabular-nums text-[#6ee7a8]">{row.seconds?.toFixed(1)} s</span>
                        : <span className="text-right text-[12.5px] text-white/45">{STATE_TEXT[row.state]}</span>}
                  </motion.li>
                )
              })}
            </ul>}
            {phase === 'running' && <p className="mt-4 text-center text-[13px] text-white/55">Asking every model at once…</p>}
            {phase === 'error' && (
              <>
                <p className="mt-5 text-center text-[13px] text-[#ffb4a8]"><Branded text={error} /></p>
                <div className="mt-4 flex gap-2">
                  <button type="button" onClick={() => void run()} className={cn(button, 'flex-1 bg-white text-black hover:bg-white/85')}>Try again</button>
                  <button type="button" onClick={onClose} className={cn(button, 'bg-white/[0.12] hover:bg-white/20')}>Close</button>
                </div>
              </>
            )}
            {phase === 'done' && result && (
              <>
                <p className="mt-4 flex items-start justify-center gap-1.5 text-center text-[13px] leading-snug text-white/70">
                  {result.chosen ? (
                    <><Check className="mt-px size-4 shrink-0 text-[#6ee7a8]" strokeWidth={2.8} aria-hidden="true" />
                      <span><span className="font-semibold text-white">{modelName(result.chosen)}</span> now goes first. {why(result)}</span></>
                  ) : 'Every model is busy right now, so the order stays as it was. Try again in a few minutes.'}
                </p>
                <button type="button" autoFocus onClick={onClose} className={cn(button, 'mt-4 w-full bg-white text-black hover:bg-white/85')}>Done</button>
              </>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}
