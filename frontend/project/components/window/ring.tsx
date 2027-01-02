'use client'

import { useEffect, useLayoutEffect, useRef, useState } from 'react'

/** The way to something new, after "Show me" (news.tsx): first the word to click, then what's on its page. */
export type Guide = 'word' | 'thing' | null
const GOES_MS = 12_000  // nobody clicked

/** The guide never stays: it ends with a click on anything else, with Esc, and by itself. */
export function useGuide() {
  const [guide, setGuide] = useState<Guide>(null)
  useEffect(() => {
    if (!guide) return
    const end = () => setGuide(null)
    const key = (event: KeyboardEvent) => { if (event.key === 'Escape') { event.preventDefault(); end() } }  // and not the page too
    const click = (event: PointerEvent) => { if (!(event.target instanceof Element && event.target.closest('[data-guided]'))) end() }
    const timer = window.setTimeout(end, GOES_MS)
    window.addEventListener('keydown', key)
    window.addEventListener('pointerdown', click, true)
    return () => { window.clearTimeout(timer); window.removeEventListener('keydown', key); window.removeEventListener('pointerdown', click, true) }
  }, [guide])
  return [guide, setGuide] as const
}

/** A line that draws itself round what it's in: one loose stroke that starts at the upper left, goes round and passes its own beginning. */
export function Ring({ x, y }: { x: number; y: number }) {
  const line = useRef<SVGSVGElement>(null), [size, setSize] = useState<[number, number] | null>(null)
  useLayoutEffect(() => {
    const inside = line.current?.parentElement
    if (inside) setSize([inside.offsetWidth + 2 * x, inside.offsetHeight + 2 * y])
  }, [x, y])
  const [w, h] = size ?? [0, 0], at = (across: number, down: number) => `${(across * w).toFixed(1)} ${(down * h).toFixed(1)}`
  return (
    <svg ref={line} className="way" aria-hidden="true" width={w} height={h} style={{ left: -x, top: -y }}>
      {size && <path pathLength="1" d={`M${at(.2, .1)}C${at(.5, -.06)} ${at(1.01, -.02)} ${at(1, .48)}S${at(.62, 1.04)} ${at(.4, 1)}S${at(-.03, .86)} ${at(0, .46)}S${at(.3, 0)} ${at(.56, .03)}`} />}
    </svg>
  )
}
