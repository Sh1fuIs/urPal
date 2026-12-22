'use client'

import { motion, type HTMLMotionProps } from 'motion/react'
import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import { KoiPond, type PondLook } from '@/lib/jarvis/koi-pond'

const STRIP: [number, number] = [20, 52]  // px: the koi swim by here, above the words (.pond-card's padding)

/** Fast urPal's cards (first start, Connect Chrome, an update): dark words on the same koi water as its island, in the look's
 *  colours. The koi swim by along the top, and rest after a while until the pointer comes. */
export function PondCard({ look, className = '', children, ...rest }: { look: PondLook; children: ReactNode } & Omit<HTMLMotionProps<'div'>, 'children'>) {
  const card = useRef<HTMLDivElement>(null)
  const water = useRef<HTMLCanvasElement>(null)
  const fish = useRef<HTMLCanvasElement>(null)
  const pond = useRef<KoiPond | null>(null)
  useLayoutEffect(() => {
    const element = card.current!, made = pond.current = new KoiPond(water.current!, fish.current!, element, look)
    const sizes = new ResizeObserver(() => made.card(element.clientWidth, element.clientHeight, STRIP))
    sizes.observe(element)
    element.addEventListener('pointermove', made.wake)
    return () => { sizes.disconnect(); element.removeEventListener('pointermove', made.wake); made.destroy(); pond.current = null }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- made once; a new look is painted below
  }, [])
  useEffect(() => pond.current?.paint(look, null), [look])
  return (
    <motion.div ref={card} className={`pond-card fast-look-${look} ${className}`} {...rest}>
      <canvas ref={water} className="pond-canvas" aria-hidden="true" />
      <canvas ref={fish} className="pond-canvas" aria-hidden="true" />
      <div className="relative">{children}</div>
    </motion.div>
  )
}
