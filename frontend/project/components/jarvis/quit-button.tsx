import { motion } from 'motion/react'
import { cn } from '@/lib/utils'

declare global {
  interface Window { chrome?: { webview?: { postMessage: (message: string) => void } } }
}

/** Asks the Windows app around the page (Launcher.cs) to quit urPal. Does nothing in a normal browser. */
export function quitUrPal() {
  window.chrome?.webview?.postMessage('quit')
}

/**
 * The red close button, like the one at the top left of a Mac window: a red dot with a soft edge, whose ×
 * shows on hover. `size` is the dot's diameter in px.
 */
export function QuitButton({ onQuit, size = 16, className }: { onQuit: () => void; size?: number; className?: string }) {
  return (
    <motion.button
      type="button"
      aria-label="Quit urPal"
      title="Quit urPal"
      onClick={event => { event.stopPropagation(); onQuit() }}
      className={cn('group/quit relative grid shrink-0 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[#ff8a85] focus-visible:ring-offset-2 focus-visible:ring-offset-black', className)}
      style={{
        width: size, height: size,
        background: 'radial-gradient(circle at 50% 35%, #ff7b73 0%, #ff5f57 55%, #f04a42 100%)',
        boxShadow: 'inset 0 0 0 0.5px rgb(0 0 0 / .28), 0 0 0 0.5px rgb(255 255 255 / .06), 0 1px 6px rgb(255 95 87 / .35)',
      }}
      whileHover={{ scale: 1.12 }}
      whileTap={{ scale: 0.86 }}
      transition={{ type: 'spring', stiffness: 520, damping: 26 }}
    >
      {/* The × is drawn like macOS draws it: two short dark strokes that only show on hover or focus. */}
      <svg viewBox="0 0 16 16" aria-hidden="true"
        className="size-[62%] opacity-0 transition-opacity duration-150 group-hover/quit:opacity-100 group-focus-visible/quit:opacity-100">
        <path d="M4.6 4.6l6.8 6.8M11.4 4.6l-6.8 6.8" stroke="#4d0000" strokeOpacity="0.78" strokeWidth="1.9" strokeLinecap="round" />
      </svg>
    </motion.button>
  )
}
