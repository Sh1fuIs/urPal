import { Check, Send } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { TaskStep } from '@/lib/jarvis/contract'
import { lookFor } from '@/lib/jarvis/steps'
import { cn } from '@/lib/utils'

const MAX_DOTS = 12

function seconds(from: number, to: number) {
  const total = Math.max(0, Math.round((to - from) / 1000))
  return total < 60 ? `${total}s` : `${Math.floor(total / 60)}m ${String(total % 60).padStart(2, '0')}s`
}

export type OrbitState = 'working' | 'needs' | 'done'

/** The collapsed island while a task runs: app icon with step dots orbiting it, what's happening, and a timer. */
export function TaskOrbit({ state, steps, startedAt, finishedAt, doneLabel }: {
  state: OrbitState
  steps: TaskStep[]
  startedAt: number
  finishedAt: number
  doneLabel: string
}) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (state === 'done') return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [state])

  const current = steps[steps.length - 1]
  const look = state === 'needs'
    ? { icon: Send, color: '#ffc46b', label: () => 'Needs you · tap to review' }
    : state === 'done'
      ? { icon: Check, color: '#6ee7a8', label: () => doneLabel }
      : lookFor(current)
  const Icon = look.icon
  // One dot per step so far (the newest is the current one), placed evenly around the icon.
  const shown = steps.slice(-MAX_DOTS)
  const count = Math.max(shown.length, 1)
  const elapsed = startedAt ? seconds(startedAt, state === 'done' && finishedAt ? finishedAt : now) : ''

  return (
    <span className="flex items-center gap-3">
      <span className="relative size-10 shrink-0" aria-hidden="true">
        <span className={cn('absolute inset-0', state === 'working' && 'animate-[spin_6s_linear_infinite]')}>
          {shown.map((step, index) => {
            const angle = (index / count) * 2 * Math.PI - Math.PI / 2
            const isCurrent = index === shown.length - 1 && state === 'working'
            return (
              <span
                key={`${index}-${step.tool}`}
                className={cn('absolute size-1.5 -translate-1/2 rounded-full transition-all duration-300',
                  isCurrent ? 'scale-150 bg-[#a5adff] shadow-[0_0_6px_#a5adff]' : state === 'needs' ? 'bg-[#ffc46b]' : 'bg-[#6ee7a8]')}
                style={{ left: 20 + 17 * Math.cos(angle), top: 20 + 17 * Math.sin(angle) }}
              />
            )
          })}
        </span>
        <span
          className="absolute inset-2 grid place-items-center rounded-full transition-colors duration-300"
          style={{ background: `${look.color}2e`, color: look.color }}
        >
          <Icon className="size-3.5" strokeWidth={2.5} />
        </span>
      </span>
      <span className="max-w-64 truncate font-bold">{look.label(current?.target ?? '')}</span>
      {elapsed && <span className="shrink-0 text-sm font-semibold text-white/70 tabular-nums">{state === 'done' ? `in ${elapsed}` : elapsed}</span>}
    </span>
  )
}
