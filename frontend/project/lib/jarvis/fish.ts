// The small island's koi while urPal listens or works (fish-view.tsx): one goes round in the dark, and a second one for a second agent.
// With everything that's done it darts off and leaves a ring, and your voice makes it swim faster. Drawn only while it's there.
import { clamp, drawKoi, follow, mix, newKoi, place, type Koi, type PondLook } from './koi-pond'

/** That island in CSS pixels: with only the koi in it, and about as big as it gets with words. */
export const FISH_SIZE = { width: 104, height: 34 }
export const FISH_OPEN = { width: 360, height: 42 }

const BESIDE = 70      // px: the water that's left beside words
const LOUDEST = 4      // the highest level the backend sends (mic.py)
const FRAME_MS = 13    // no more than about 70 pictures a second, whatever the screen can do
const RING_S = 1       // how long a ring is there
const SPOTS: Koi['spots'] = [[.16, .1, .95], [.42, -.45, .8], [.62, .35, .6], [.84, -.1, .55]]
/** urPal's colour and its second agent's in each look, as their cursors have them (cursors.py, THEMES). */
export const AGENTS: Record<PondLook, [string, string]> = {
  sunset: ['#ff7a30', '#ff5478'], citrus: ['#ff8c00', '#2a1200'], tangerine: ['#ff8c00', '#ff5e62'], peach: ['#ff9628', '#ff708c'],
}

/** A colour on its way to white (255) or black (0). */
const toned = (colour: string, to: number, part: number) =>
  `rgb(${[1, 3, 5].map(at => Math.round(mix(parseInt(colour.slice(at, at + 2), 16), to, part))).join(',')})`

export class Fish {
  private canvas: HTMLCanvasElement
  private pen: CanvasRenderingContext2D | null
  private readonly calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  private koi = newKoi().slice(0, 2).map(koi => Object.assign(koi, { long: 56, size: .5, body: '#fff', spots: SPOTS }))
  /** Where each is on its round, how much it darts, and the ring it left: where, and how old. */
  private ways = [0, Math.PI].map(at => ({ at, dart: 0, x: 0, y: 0, ring: RING_S }))
  private count = 1
  private beside = false
  private tall = false
  private slow = false
  private wide = FISH_SIZE.width
  private middle = FISH_SIZE.height / 2
  private level = 0
  private loud = 0
  private frame = 0
  private last = 0

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas
    this.pen = canvas.getContext('2d')
    this.koi.forEach((koi, i) => { const [x, y] = this.spot(i); place(koi, x, y, Math.PI / 2 + this.ways[i].at) })
    window.addEventListener('urpal-voice-level', this.heard)
    if (!this.calm) this.frame = window.requestAnimationFrame(this.tick)
  }

  destroy() {
    window.removeEventListener('urpal-voice-level', this.heard)
    window.cancelAnimationFrame(this.frame)
  }

  /** look: the colours. count: how many agents. beside: something stands next to it (tall: words). slow: it waits for you. */
  set(look: PondLook, count: number, { beside, tall, slow }: { beside: boolean; tall: boolean; slow: boolean }) {
    this.koi.forEach((koi, i) => Object.assign(koi, { red: AGENTS[look][i], edge: toned(AGENTS[look][i], 0, .2), fins: toned(AGENTS[look][i], 255, .78) }))
    if (count > 1 && this.count < 2) this.koi[1].size = .1  // it comes up out of the deep
    Object.assign(this, { count, beside, tall, slow })
    if (!this.calm) return
    this.wide = beside ? BESIDE : FISH_SIZE.width
    this.middle = (tall ? FISH_OPEN : FISH_SIZE).height / 2
    this.koi.forEach((koi, i) => {  // still: one in the middle, two above each other
      const way = i ? -1 : 1
      koi.size = .5
      place(koi, this.wide / 2 + way * koi.long * koi.size / 2, this.middle - (count > 1 ? way * 7.5 : 0), i * Math.PI)
    })
    this.draw()
  }

  /** Something is done, by the first or the second of them. */
  step(who: number) {
    const way = this.ways[who], [x, y] = this.koi[who]?.joints[0] ?? []
    if (way) Object.assign(way, { dart: 1, ring: 0, x, y })
  }

  private heard = (event: Event) => { this.level = clamp(Number((event as CustomEvent).detail) / LOUDEST || 0) }

  private spot(i: number): [number, number] {
    const at = this.ways[i].at
    return [this.wide / 2 + (this.wide / 2 - 20) * Math.cos(at), this.middle + 7.5 * Math.sin(at)]
  }

  private tick = (now: number) => {
    this.frame = window.requestAnimationFrame(this.tick)
    if (now - this.last < FRAME_MS) return
    const dt = Math.min(.05, (now - (this.last || now)) / 1000), ease = 1 - Math.exp(-dt * 7)
    this.last = now
    this.wide += ((this.beside ? BESIDE : FISH_SIZE.width) - this.wide) * ease
    this.middle += ((this.tall ? FISH_OPEN : FISH_SIZE).height / 2 - this.middle) * ease
    this.loud += (this.level - this.loud) * (1 - Math.exp(-dt * (this.level > this.loud ? 17 : 3.6)))
    this.ways.forEach((way, i) => {
      const koi = this.koi[i]
      way.dart = Math.max(0, way.dart - dt * 1.5)
      way.ring += dt
      const fast = (this.slow ? .4 : .85) + way.dart * 3.2 + this.loud * 1.6
      way.at += dt * fast
      koi.beat += dt * (4 + fast * 4.5)
      koi.size += (.5 - koi.size) * ease
      const [x, y] = this.spot(i)
      if (Math.hypot(x - koi.x, y - koi.y) > .01) koi.turn = Math.atan2(y - koi.y, x - koi.x)
      Object.assign(koi, { x, y })
      follow(koi)
    })
    this.canvas.parentElement?.style.setProperty('--loud', this.loud.toFixed(2))
    this.draw()
  }

  private draw() {
    const { pen, canvas } = this, sharp = clamp(window.devicePixelRatio || 1, 2, 3), wide = Math.round(FISH_SIZE.width * sharp), tall = Math.round(FISH_OPEN.height * sharp)
    if (!pen) return
    if (canvas.width !== wide || canvas.height !== tall) { canvas.width = wide; canvas.height = tall }
    pen.setTransform(sharp, 0, 0, sharp, 0, 0)
    pen.clearRect(0, 0, FISH_SIZE.width, FISH_OPEN.height)
    for (const [i, { x, y, ring }] of this.ways.slice(0, this.count).entries()) {
      if (ring < RING_S) {
        const part = ring / RING_S
        pen.beginPath()
        pen.ellipse(x, y, 3 + part * 17, 2 + part * 11, 0, 0, Math.PI * 2)
        pen.lineWidth = 1
        pen.strokeStyle = `rgba(255,255,255,${.42 * (1 - part) ** 1.6})`
        pen.stroke()
      }
      drawKoi(pen, this.koi[i], false)
    }
  }
}
