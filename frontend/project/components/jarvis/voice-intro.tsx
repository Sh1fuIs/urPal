'use client'

import { useEffect, useRef, type RefObject } from 'react'
import { Flight, plane } from '@/lib/jarvis/picture-canvas'
import { HAND, type Point } from '@/lib/jarvis/picture-layouts'

/** The voice introduction: 'done' once voice mode was used, otherwise how many times it was put off. */
export const VOICE_INTRO = 'urpal-voice-intro'
/** "Skip for later" brings it back at the next start, this many times in all. */
export const VOICE_INTRO_MOST = 3

export function voiceIntroDue(get: (key: string) => string | null) {
  const saved = get(VOICE_INTRO)
  return saved !== 'done' && Number(saved || 0) < VOICE_INTRO_MOST
}

const SKY = 64         // px at the top of the card that the plane has for itself
const OPENS_MS = 650   // the island opens first
const FLIES_MS = 1500
const RESTS_MS = 3400  // by the mic, before it flies again
const FLIGHTS = 4      // then it stays there, and nothing moves any more
const ORANGE = '#f2602f'

const ease = (f: number) => f < .5 ? 2 * f * f : 1 - (2 - 2 * f) ** 2 / 2

/** From the words up to the mic, as x and y at f from 0 to 1. */
function way(from: Point, mic: Point, f: number): Point {
  const a: Point = [from[0] + (mic[0] - from[0]) * .4, from[1] + 34], b: Point = [mic[0] + 6, from[1] + 26], g = 1 - f
  const at = (i: 0 | 1) => g ** 3 * from[i] + 3 * g * g * f * a[i] + 3 * g * f * f * b[i] + f ** 3 * mic[i]
  return [at(0), at(1)]
}

/** Under the open island, the first time in the Fast urPal app once Chrome is connected or skipped: what voice mode does, and the
 *  paper plane that also draws the answers flies to the mic. */
export function VoiceIntro({ mic, onSkip }: { mic: RefObject<HTMLElement | null>; onSkip: () => void }) {
  const sky = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = sky.current, g = canvas?.getContext('2d')
    if (!canvas || !g) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let frame = 0, began = 0, flight = new Flight(), last = -1
    const draw = (now: number) => {
      began ||= now
      const box = canvas.getBoundingClientRect(), sharp = Math.min(2, window.devicePixelRatio || 1), button = mic.current?.getBoundingClientRect()
      const width = Math.round(box.width * sharp), height = Math.round(box.height * sharp)
      if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height }
      g.setTransform(sharp, 0, 0, sharp, 0, 0)
      g.clearRect(0, 0, box.width, box.height)
      const t = now - began - OPENS_MS, round = Math.floor(t / (FLIES_MS + RESTS_MS)), f = still || round >= FLIGHTS ? 1 : Math.min(1, (t - round * (FLIES_MS + RESTS_MS)) / FLIES_MS)
      if (button && (t >= 0 || still)) {
        const end: Point = [button.left + button.width / 2 - box.left, button.bottom - box.top + 2], from: Point = [142, box.height - 34]
        const shown = still || round > 0 ? 1 : ease(f)
        g.save()
        g.beginPath()
        g.rect(0, 0, 14 + 130 * Math.min(1, shown * 2), box.height)
        g.clip()
        g.font = `600 21px ${HAND}`
        g.fillStyle = ORANGE
        g.fillText('Click here', 20, box.height - 26)
        g.restore()
        g.fillStyle = ORANGE
        for (let i = 1; i <= 22; i++) {
          if (i / 22 > shown - .06) break
          const [x, y] = way(from, end, i / 22 * .84)
          g.globalAlpha = .75
          g.beginPath()
          g.arc(x, y, 1.9, 0, 7)
          g.fill()
        }
        g.globalAlpha = 1
        if (round !== last) { flight = new Flight(); last = round }
        const nudge = still || f < 1 || round >= FLIGHTS ? 0 : 3.5 * Math.sin((t - round * (FLIES_MS + RESTS_MS) - FLIES_MS) / 230)
        if (still) plane(g, end[0], end[1], -Math.PI / 2, .85, 1)
        else if (f < 1) flight.to(g, way(from, end, ease(f)), now, { size: .85 })
        else plane(g, end[0], end[1] + Math.abs(nudge), -Math.PI / 2 - .04, .85, 1)
      }
      frame = still && button || round >= FLIGHTS ? 0 : requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [mic])
  return (<>
    {/* Both are dialogs, so the window's shape takes them in (Launcher.cs); never modal and never focused. */}
    <dialog open aria-labelledby="voice-intro" className="fast-ask voice-intro" style={{ paddingTop: SKY }} onPointerDown={event => event.stopPropagation()}>
      <h2 id="voice-intro" className="text-[18px] leading-tight font-bold">Just talk to urPal</h2>
      <p className="mt-1 text-[14px] leading-snug font-medium">Voice mode is now much more precise: it picks out your voice, even with a video playing or a noisy room around you.</p>
      <ol className="mt-2.5 flex flex-col gap-1.5 text-[13.5px] leading-snug font-medium">
        {['Press the mic.', 'Say what you want, the way you’d ask a friend: open YouTube and play some lofi.', 'It does it, then listens for the next thing until you turn the mic off.'].map((step, i) => (
          <li key={step} className="flex gap-2"><span className="mt-px grid size-[18px] shrink-0 place-items-center rounded-full bg-[#ff7a30] text-[11px] font-extrabold text-white" aria-hidden="true">{i + 1}</span>{step}</li>
        ))}
      </ol>
      <button type="button" onClick={onSkip} className="mt-3 w-full rounded-full bg-black/[0.08] px-4 py-2 text-[13.5px] font-bold hover:bg-black/[0.14]">Skip for later</button>
      <p className="mt-2 text-[11.5px] leading-snug font-medium text-black/55">Your voice goes to Gemini with your own key, only while voice mode is on.</p>
    </dialog>
    <dialog open aria-hidden="true" className="voice-sky" style={{ height: `calc(100% + ${8 + SKY}px)` }}><canvas ref={sky} className="block size-full" /></dialog>
  </>)
}
