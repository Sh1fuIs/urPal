'use client'

import { X } from 'lucide-react'
import { useEffect, useRef, useState, type RefObject } from 'react'
import { PictureCanvas, VIEW } from '@/lib/jarvis/picture-canvas'
import { openBox, type Box, type Picture } from '@/lib/jarvis/picture-layouts'

/** An answer's drawing. high: the answer itself is right under the island (after the agents), so the drawing must end above the
 *  middle of the screen: urPal's bubble moves under it by itself (Buddy.cs, UnderIsland). */
export type ShownPicture = { picture: Picture; high: boolean }

const WIDEST = 680, NARROWEST = 380  // px; with less room than that its words couldn't be read
const GAP = 8
const PAD = 8  // inside the card, above and below
const STAY_MS = 90_000  // after that it goes, unless the pointer is on it

/** The white sheet under the island on which urPal draws. The answer is up already; this comes when it's ready, never takes the
 *  focus, and goes with the X, the next thing they say or ask, or after a while. */
export function PictureCard({ shown: { picture, high }, island, onClose }: { shown: ShownPicture; island: RefObject<HTMLElement | null>; onClose: () => void }) {
  const card = useRef<HTMLDialogElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [ready, setReady] = useState(false)
  const close = useRef(onClose)
  close.current = onClose

  useEffect(() => {
    let live = true, art: PictureCanvas | undefined, watch: ResizeObserver | undefined
    let width = 0
    /** Under the island, or beside it when it swam away; false when there's no room to read it. */
    const place = (again: boolean) => {
      const region = island.current?.querySelector('.urpal-region')?.getBoundingClientRect()
      if (!live || !art || !region || !card.current || !canvas.current) return true
      const tall = window.innerHeight, lowest = tall * (high ? .5 : .6) - 6
      const room = (top: number, bottom = lowest) => Math.min(WIDEST, window.innerWidth - 24, (Math.min(bottom, lowest) - top - 2 * PAD - 2) * VIEW.width / art!.height)
      const beside = room(GAP), reach = beside / 2 + GAP, middle = window.innerWidth / 2
      const under = region.bottom + GAP, clear = region.left > middle + reach || region.right < middle - reach, above = room(GAP, region.top - GAP)
      const top = clear || above > room(under) ? GAP : under
      if (again || !width) {
        width = Math.floor(clear ? beside : Math.max(above, room(under)))
        if (width < NARROWEST) return false
        canvas.current.style.width = `${width}px`
        canvas.current.style.height = `${Math.round(width * art.height / VIEW.width)}px`
        art.fit(width)
      }
      card.current.style.top = `${Math.round(top)}px`
      return true
    }
    const resized = () => { if (!place(true)) close.current() }
    // The drawings are only loaded once there is something to draw.
    void import('@/lib/jarvis/quickdraw.json').then(drawings => {
      if (!live || !canvas.current) return
      openBox(drawings.default as unknown as Box)
      art = new PictureCanvas(canvas.current, picture)
      if (!place(true)) return close.current()
      setReady(true)
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) art.show()
      else art.play()
      const region = island.current?.querySelector('.urpal-region')
      watch = new ResizeObserver(() => place(false))  // the island opens or closes above it
      if (region) watch.observe(region)
      window.addEventListener('resize', resized)
    }).catch(() => close.current())
    return () => {
      live = false
      art?.stop()
      watch?.disconnect()
      window.removeEventListener('resize', resized)
    }
  }, [picture, high, island])

  const [over, setOver] = useState(false)
  useEffect(() => {
    if (over) return
    const timer = window.setTimeout(() => close.current(), STAY_MS)
    return () => window.clearTimeout(timer)
  }, [over, picture])

  return (
    // A dialog, so the window's shape takes it in (Launcher.cs); never modal and never focused.
    <dialog ref={card} open={ready} aria-label={`Drawing: ${picture.title}`} className="picture-card" style={{ padding: `${PAD}px 0` }}
      onPointerEnter={() => setOver(true)} onPointerLeave={() => setOver(false)}>
      <canvas ref={canvas} aria-hidden="true" className="block" />
      <ul className="sr-only">{picture.items.map((item, i) => <li key={i}>{[item.words, item.number, item.unit, item.more, ...(item.cells ?? [])].filter(Boolean).join(' ')}</li>)}</ul>
      <button type="button" aria-label="Close the drawing" onClick={onClose}
        className="absolute top-2 right-2 grid size-7 place-items-center rounded-full text-black/45 hover:bg-black/[0.07] hover:text-black">
        <X className="size-4" strokeWidth={2.6} aria-hidden="true" />
      </button>
    </dialog>
  )
}
