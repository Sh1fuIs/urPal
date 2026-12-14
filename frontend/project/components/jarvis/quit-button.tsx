import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'

declare global {
  interface Window { chrome?: { webview?: { postMessage: (message: string) => void } } }
}

/** Asks the Windows app around the page (Launcher.cs) to quit urPal. Does nothing in a normal browser. */
export function quitUrPal() {
  window.chrome?.webview?.postMessage('quit')
}

/** How long the button waits for the second click before it goes back to a plain dot. */
export const QUIT_CONFIRM_MS = 3000

/**
 * The red close button, like the one at the top left of a Mac window: a red dot with a soft edge, whose ×
 * shows on hover. It never quits on one click: the first click stretches it into a "Quit urPal" pill, and only
 * a second click on that pill quits. Clicking anywhere else, Escape or 3 seconds put it back.
 * `size` is the dot's diameter in px.
 */
export function QuitButton({ onQuit, size = 16, className }: { onQuit: () => void; size?: number; className?: string }) {
  const [armed, setArmed] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!armed) return
    const timer = window.setTimeout(() => setArmed(false), QUIT_CONFIRM_MS)
    const away = (event: PointerEvent) => { if (!button.current?.contains(event.target as Node)) setArmed(false) }
    document.addEventListener('pointerdown', away, true)
    return () => { window.clearTimeout(timer); document.removeEventListener('pointerdown', away, true) }
  }, [armed])

  const tall = Math.max(size, 24)
  return (
    <motion.button
      ref={button}
      type="button"
      aria-label={armed ? 'Click again to quit urPal' : 'Quit urPal'}
      title={armed ? 'Click again to quit urPal' : 'Quit urPal (asks first)'}
      data-armed={armed}
      onClick={event => {
        event.stopPropagation()
        if (armed) onQuit()
        else setArmed(true)
      }}
      onKeyDown={event => { if (event.key === 'Escape' && armed) { event.stopPropagation(); setArmed(false) } }}
      className={cn('group/quit relative flex shrink-0 items-center justify-center overflow-hidden whitespace-nowrap rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[#ff8a85] focus-visible:ring-offset-2 focus-visible:ring-offset-black', className)}
      style={{
        // Width and height ease between the dot and the pill in CSS (interpolate-size lets "auto" animate).
        width: armed ? 'auto' : size, height: armed ? tall : size, minWidth: size, interpolateSize: 'allow-keywords',
        transition: 'width 380ms cubic-bezier(.2, .9, .25, 1.1), height 380ms cubic-bezier(.2, .9, .25, 1.1)',
        background: 'radial-gradient(circle at 50% 35%, #ff7b73 0%, #ff5f57 55%, #f04a42 100%)',
        boxShadow: 'inset 0 0 0 0.5px rgb(0 0 0 / .28), 0 0 0 0.5px rgb(255 255 255 / .06), 0 1px 6px rgb(255 95 87 / .35)',
      }}
      whileHover={armed ? { scale: 1.04 } : { scale: 1.12 }}
      whileTap={{ scale: 0.9 }}
      transition={{ type: 'spring', stiffness: 420, damping: 30 }}
    >
      {/* While it waits for the second click, a darker band drains away: the time left to confirm. */}
      {armed && (
        <motion.span aria-hidden="true" className="pointer-events-none absolute inset-0 origin-right bg-black/18"
          initial={{ scaleX: 1 }} animate={{ scaleX: 0 }} transition={{ duration: QUIT_CONFIRM_MS / 1000, ease: 'linear' }} />
      )}
      <AnimatePresence mode="popLayout" initial={false}>
        {armed ? (
          <motion.span key="ask" className="relative px-3 text-[12.5px] font-bold text-white"
            initial={{ opacity: 0, filter: 'blur(4px)' }} animate={{ opacity: 1, filter: 'blur(0px)' }}
            exit={{ opacity: 0, filter: 'blur(4px)' }} transition={{ duration: 0.2, delay: 0.06 }}>
            Quit urPal
          </motion.span>
        ) : (
          /* The × is drawn like macOS draws it: two short dark strokes that only show on hover or focus. */
          <motion.svg key="x" viewBox="0 0 16 16" aria-hidden="true" style={{ width: size * 0.62, height: size * 0.62 }}
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.12 }}
            className="[&>path]:opacity-0 [&>path]:transition-opacity [&>path]:duration-150 group-hover/quit:[&>path]:opacity-100 group-focus-visible/quit:[&>path]:opacity-100">
            <path d="M4.6 4.6l6.8 6.8M11.4 4.6l-6.8 6.8" stroke="#4d0000" strokeOpacity="0.78" strokeWidth="1.9" strokeLinecap="round" />
          </motion.svg>
        )}
      </AnimatePresence>
    </motion.button>
  )
}
