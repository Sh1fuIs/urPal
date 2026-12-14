import { motion } from 'motion/react'
import { cn } from '@/lib/utils'

/**
 * Stops the task that's running, at once: one click, no confirm (stopping can't do harm, it only ends the task).
 * A white square in a soft pill, like a media stop button. `compact` is the round version for the closed island.
 */
export function StopButton({ onStop, stopping, compact = false, className }: {
  onStop: () => void; stopping: boolean; compact?: boolean; className?: string
}) {
  return (
    <motion.button
      type="button"
      aria-label={stopping ? 'Stopping the task' : 'Stop the task'}
      title={stopping ? 'Stopping…' : 'Stop the task now'}
      disabled={stopping}
      onClick={event => { event.stopPropagation(); onStop() }}
      className={cn('flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-white/[0.14] font-semibold text-white outline-none',
        'shadow-[inset_0_1px_0_rgba(255,255,255,.18)] hover:bg-white/[0.22] focus-visible:ring-2 focus-visible:ring-[#a5adff] disabled:opacity-60',
        compact ? 'size-[26px]' : 'h-[30px] px-3 text-[13px]', className)}
      whileHover={stopping ? undefined : { scale: 1.06 }}
      whileTap={{ scale: 0.92 }}
      transition={{ type: 'spring', stiffness: 420, damping: 30 }}
    >
      <span aria-hidden="true" className={cn('rounded-[3px] bg-white', compact ? 'size-[9px]' : 'size-[10px]')} />
      {!compact && <span>{stopping ? 'Stopping…' : 'Stop'}</span>}
    </motion.button>
  )
}
