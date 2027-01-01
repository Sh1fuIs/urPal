/** The paper plane of the voice introduction (voice-intro.tsx), and the hand its words are written in. */
export const HAND = '"Segoe Print","Ink Free","Segoe UI",cursive'
export type Point = [x: number, y: number]

const ORANGE = '#ff8a2a'
const TRAIL_MS = 520

/** The plane, seen from above: two wings and the fold between them. Its nose is at x, y. */
export function plane(g: CanvasRenderingContext2D, x: number, y: number, turned: number, size: number, alpha: number) {
  const shape = (points: Point[], fill?: string) => {
    g.beginPath()
    points.forEach(([px, py], i) => i ? g.lineTo(px, py) : g.moveTo(px, py))
    g.closePath()
    if (fill) { g.fillStyle = fill; g.fill() }
  }
  g.save()
  g.translate(x, y)
  g.lineJoin = 'round'
  g.save()  // its shadow is always below it, however it's turned
  g.translate(5 * size, 9 * size)
  g.rotate(turned)
  g.scale(size, size)
  g.globalAlpha = alpha * .16
  shape([[0, 0], [-35, -14], [-27, 0], [-35, 14]], '#46190a')
  g.restore()
  g.rotate(turned)
  g.scale(size, size)
  g.globalAlpha = alpha
  shape([[0, 0], [-35, -14], [-27, -1.5]], '#fff')
  shape([[0, 0], [-35, 14], [-27, 1.5]], '#ffe2cb')
  shape([[0, 0], [-27, -1.5], [-31, 0], [-27, 1.5]], '#f2592b')
  g.lineWidth = 1.7
  g.strokeStyle = '#c8431b'
  shape([[0, 0], [-35, -14], [-27, -1.5], [-31, 0], [-27, 1.5], [-35, 14]])
  g.stroke()
  g.restore()
}

/** The plane on its way: it turns softly, however wild the line is, and leaves dots behind in the air. */
export class Flight {
  private at: { x: number; y: number; turned: number; alpha: number; size: number; when: number } | null = null
  private trail: { x: number; y: number; when: number }[] = []

  to(g: CanvasRenderingContext2D, [x, y]: Point, when: number, { alpha = 1, size = 1, air = false } = {}) {
    const at = this.at ??= { x: x - 1, y, turned: -.35, alpha: 0, size, when }
    const passed = Math.min(50, when - at.when), dx = x - at.x, dy = y - at.y
    if (Math.hypot(dx, dy) > .4) {
      const turn = Math.atan2(dy, dx) - at.turned
      at.turned += Math.atan2(Math.sin(turn), Math.cos(turn)) * (1 - Math.exp(-passed / (air ? 70 : 130)))
    }
    Object.assign(at, { x, y, when, alpha: at.alpha + (alpha - at.alpha) * .25, size: at.size + (size - at.size) * .12 })
    const last = this.trail[this.trail.length - 1], tail: Point = [x - 32 * at.size * Math.cos(at.turned), y - 32 * at.size * Math.sin(at.turned)]
    if (air && (!last || Math.hypot(tail[0] - last.x, tail[1] - last.y) > 13)) this.trail.push({ x: tail[0], y: tail[1], when })
    this.trail = this.trail.filter(dot => when - dot.when < TRAIL_MS)
    g.save()
    g.fillStyle = ORANGE
    for (const dot of this.trail) {
      g.globalAlpha = (1 - (when - dot.when) / TRAIL_MS) * .55 * at.alpha
      g.beginPath()
      g.arc(dot.x, dot.y, 2.1, 0, 7)
      g.fill()
    }
    g.restore()
    plane(g, x, y, at.turned, at.size, at.alpha)
  }
}
