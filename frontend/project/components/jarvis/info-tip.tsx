'use client'

import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** A small ⓘ beside an important button: click it for a short note on what the button does and what it can do. */
export function InfoTip({ title, children, align = 'right', className }: {
  title: string
  children: ReactNode
  /** Which edge of the ⓘ the note lines up with, so it opens towards the middle of the island. */
  align?: 'left' | 'right'
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const ref = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    if (!open) return
    // A click anywhere else closes it, and it goes away on its own after a while.
    const away = (event: PointerEvent) => { if (!ref.current?.contains(event.target as Node)) setOpen(false) }
    const timer = window.setTimeout(() => setOpen(false), 15_000)
    document.addEventListener('pointerdown', away, true)
    return () => { document.removeEventListener('pointerdown', away, true); window.clearTimeout(timer) }
  }, [open])
  return (
    <span ref={ref} className={cn('relative inline-flex shrink-0', className)}>
      <button type="button" aria-label={`About ${title}`} aria-expanded={open} aria-controls={id}
        onClick={event => { event.stopPropagation(); setOpen(value => !value) }}
        className={cn('grid size-[18px] place-items-center rounded-full border text-[11px] font-bold italic normal-case leading-none transition-colors',
          'focus-visible:outline-2 focus-visible:outline-[#a5adff]',
          open ? 'border-[#a5adff] bg-[#a5adff]/20 text-white' : 'border-white/25 text-white/60 hover:border-white/50 hover:text-white')}
        style={{ fontFamily: 'Georgia, "Times New Roman", serif' }}>
        i
      </button>
      <AnimatePresence>
        {open && (
          <motion.span id={id} role="note"
            initial={{ opacity: 0, y: -4, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4, scale: 0.96 }}
            transition={{ duration: 0.16 }}
            className={cn('absolute top-[calc(100%+8px)] z-30 block w-[250px] rounded-2xl border border-white/15 bg-[#15161b] p-3 text-left',
              'text-[12.5px] font-medium normal-case tracking-normal leading-snug text-white/80 shadow-[0_12px_28px_-8px_rgba(0,0,0,.7)]',
              align === 'right' ? 'right-[-8px]' : 'left-[-8px]')}
            style={{ transformOrigin: align === 'right' ? 'top right' : 'top left' }}>
            <span className="mb-1 block text-[13px] font-bold text-white">{title}</span>
            {children}
          </motion.span>
        )}
      </AnimatePresence>
    </span>
  )
}
