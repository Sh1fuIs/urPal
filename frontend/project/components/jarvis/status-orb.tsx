import type { JarvisStatus } from '@/lib/jarvis/contract'
import { cn } from '@/lib/utils'

const ORB_COLOR_BY_STATUS: Record<JarvisStatus, string> = {
  idle: 'bg-linear-to-br from-sky-300 to-violet-400',
  working: 'bg-linear-to-br from-cyan-300 to-blue-500',
  done: 'bg-emerald-400',
  error: 'bg-rose-400',
}

export function StatusOrb({ status }: { status: JarvisStatus }) {
  const isWorking = status === 'working'

  return (
    <span aria-hidden="true" className="relative flex size-3 shrink-0 items-center justify-center">
      {isWorking && <span className="absolute inset-0 animate-ping rounded-full bg-cyan-300/60" />}
      <span
        className={cn(
          'size-2.5 rounded-full transition-colors duration-300',
          ORB_COLOR_BY_STATUS[status],
          status === 'idle' && 'animate-pulse',
        )}
      />
    </span>
  )
}
