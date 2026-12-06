import {
  AppWindow, Check, CirclePlay, Code, Contact, Eye, FileText, Globe, Keyboard, Mail, MessageCircle,
  MousePointerClick, ScrollText, Search, Send, Sparkles, Terminal, type LucideIcon,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { TaskStep } from '@/lib/jarvis/contract'
import { cn } from '@/lib/utils'

type AppLook = { icon: LucideIcon; color: string; label: (target: string) => string }

const LOOKS: Record<string, AppLook> = {
  whatsapp: { icon: MessageCircle, color: '#4ade80', label: () => 'Working in WhatsApp' },
  gmail: { icon: Mail, color: '#f87171', label: () => 'Working in Gmail' },
  research: { icon: Search, color: '#a5adff', label: () => 'Researching' },
  read_page: { icon: Globe, color: '#60a5fa', label: () => 'Reading a page' },
  web: { icon: Globe, color: '#60a5fa', label: () => 'Opening the browser' },
  youtube: { icon: CirclePlay, color: '#f87171', label: () => 'Checking YouTube' },
  run_powershell: { icon: Terminal, color: '#5eead4', label: () => 'Running a command' },
  run_python: { icon: Code, color: '#facc15', label: () => 'Running a script' },
  type_in_window: { icon: Keyboard, color: '#c4b5fd', label: target => `Typing into ${target || 'a window'}` },
  press_keys: { icon: Keyboard, color: '#c4b5fd', label: target => `Pressing keys in ${target || 'a window'}` },
  click_in_window: { icon: MousePointerClick, color: '#c4b5fd', label: target => `Clicking in ${target || 'a window'}` },
  look_at_window: { icon: Eye, color: '#a5adff', label: target => `Looking at ${target || 'a window'}` },
  scroll_window: { icon: ScrollText, color: '#a5adff', label: target => `Reading ${target || 'a window'}` },
  list_windows: { icon: AppWindow, color: '#a5adff', label: () => 'Checking open windows' },
  open_app: { icon: AppWindow, color: '#5eead4', label: target => `Opening ${target || 'an app'}` },
  create_file: { icon: FileText, color: '#5eead4', label: () => 'Writing a file' },
  find_contact: { icon: Contact, color: '#a5adff', label: () => 'Finding a contact' },
}
const THINKING: AppLook = { icon: Sparkles, color: '#a5adff', label: () => 'Thinking' }

/** The app a step happens in: messaging tools by name, window tools by the window they target. */
function lookFor(step?: TaskStep): AppLook {
  if (!step) return THINKING
  const { tool } = step
  const target = step.target.toLowerCase()
  if (tool.includes('whatsapp') || target.includes('whatsapp')) return LOOKS.whatsapp
  if (tool.includes('gmail') || target.includes('gmail')) return LOOKS.gmail
  if (tool.includes('youtube')) return LOOKS.youtube
  if (tool === 'open_url' || tool === 'show_google_results') return LOOKS.web
  return LOOKS[tool] ?? THINKING
}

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
