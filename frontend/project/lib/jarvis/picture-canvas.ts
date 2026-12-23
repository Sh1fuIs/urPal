import { HAND, layOut, type Colour, type Line, type Picture, type Point, type Stroke } from './picture-layouts'

/** Draws a picture line by line, with a paper plane whose nose is the pen. */
const COLOURS: Record<Colour, [string, string]> = {
  main: ['#ff8a2a', '#f2472f'], second: ['#2aa7a0', '#13807b'], good: ['#4fae4a', '#2c8a3a'], bad: ['#e5483a', '#c22f2b'], ink: ['#4a2a1a', '#33180c'],
}
const EDGE = 'rgb(255 255 255 / .92)'  // round every line, so one that crosses another can be told apart
/** The part of the sheet that the card can show; it's as high as what's on it. */
export const VIEW = { x: 44, y: 78, width: 872, height: 402 }
const AIR = 16  // above and below what's on it
const LONGEST_MS = 2700  // the lines alone; the words and the gaps come on top
const LEAVE_MS = 900  // the plane flies off
const TRAIL_MS = 520

const ease = (f: number) => f < .5 ? 2 * f * f : 1 - (2 - 2 * f) ** 2 / 2
const isLine = (stroke: Stroke): stroke is Line => 'p' in stroke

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
    g.fillStyle = COLOURS.main[0]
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

function paint(g: CanvasRenderingContext2D, colour: Colour) {
  const fill = g.createLinearGradient(180, 80, 800, 500)
  fill.addColorStop(0, COLOURS[colour][0])
  fill.addColorStop(1, COLOURS[colour][1])
  return fill
}

/** A part of one line or of some words; the line is thinner at its ends, as from a brush. */
function drawStroke(g: CanvasRenderingContext2D, stroke: Stroke, from: number, to: number) {
  g.lineCap = g.lineJoin = 'round'
  if (!isLine(stroke)) {
    const { t, x, y, size, mid, c } = stroke
    g.save()
    g.font = `600 ${size}px ${HAND}`
    g.textAlign = mid ? 'center' : 'left'
    const wide = g.measureText(t).width + 16, left = (mid ? x - wide / 2 + 8 : x) - 8
    g.beginPath()
    g.rect(left + wide * from, y - size * 1.5, wide * (to - from), size * 2.4)
    g.clip()
    g.lineWidth = 6
    g.strokeStyle = EDGE
    g.strokeText(t, x, y)
    g.fillStyle = paint(g, c)
    g.fillText(t, x, y)
    g.restore()
    return
  }
  const { p, w, c, small, band } = stroke, last = p.length - 1, a = Math.floor(last * from), b = Math.floor(last * to)
  if (b <= a) return
  if (band) {
    g.save()
    g.globalAlpha = .3
    g.lineCap = 'butt'
    g.lineWidth = w
    g.strokeStyle = COLOURS[c][0]
    g.beginPath()
    g.moveTo(...p[a])
    for (let i = a + 1; i <= b; i++) g.lineTo(...p[i])
    g.stroke()
    g.restore()
    return
  }
  const brush = (more: number, style: string | CanvasGradient) => {
    g.strokeStyle = style
    for (let i = a + 1; i <= b; i++) {
      const f = i / last
      g.lineWidth = w * 1.25 * (.42 + .58 * Math.min(1, Math.min(f, 1 - f) * 9 + .05) + .12 * Math.sin(i * .19)) + more
      g.beginPath()
      g.moveTo(...p[i - 1])
      g.lineTo(...p[i])
      g.stroke()
    }
  }
  if (!small) brush(4.5, EDGE)
  brush(0, paint(g, c))
}

/** From where to where on the sheet the lines go, downwards. */
function reach(strokes: Stroke[]) {
  const all = strokes.flatMap(stroke => isLine(stroke) ? stroke.p.flatMap(at => [at[1] - stroke.w / 2, at[1] + stroke.w / 2]) : [stroke.y - stroke.size, stroke.y + stroke.size * .5])
  return all.reduce(([top, bottom], y) => [Math.min(top, y), Math.max(bottom, y)], [Infinity, -Infinity])
}

/** One picture on its canvas: play() draws it, or show() has it there at once. */
export class PictureCanvas {
  readonly height: number
  private top: number
  private strokes: { stroke: Stroke; starts: number; takes: number }[] = []
  private total = 0
  private finished = 0  // how many are on `kept` already
  private began = 0
  private frame = 0
  private scale = 1
  private flight = new Flight()
  private kept = document.createElement('canvas')  // what's finished: drawn once, not in every frame

  constructor(private canvas: HTMLCanvasElement, picture: Picture) {
    const strokes = layOut(picture), speed = Math.max(1.3, strokes.reduce((sum, stroke) => sum + stroke.n, 0) / LONGEST_MS)
    for (const stroke of strokes) {
      const small = isLine(stroke) && stroke.small, takes = Math.max(small ? 46 : isLine(stroke) ? 80 : 90, stroke.n / speed)
      this.strokes.push({ stroke, starts: this.total, takes })
      this.total += takes + (small ? 20 : isLine(stroke) ? 45 : 18)
    }
    const [top, bottom] = reach(strokes)
    this.top = Math.max(VIEW.y, top - AIR)
    this.height = Math.min(VIEW.y + VIEW.height, Math.ceil(bottom + AIR)) - this.top
  }

  /** To how wide the card is, in CSS pixels. */
  fit(width: number) {
    this.scale = width / VIEW.width * Math.min(2, window.devicePixelRatio || 1)
    for (const canvas of [this.canvas, this.kept]) {
      canvas.width = Math.round(VIEW.width * this.scale)
      canvas.height = Math.round(this.height * this.scale)
    }
    this.finished = 0
    if (!this.frame && this.began) this.draw(this.began + this.total + LEAVE_MS)
  }

  play() {
    this.began = performance.now()
    const next = (now: number) => {
      this.draw(now)
      this.frame = now - this.began < this.total + LEAVE_MS ? requestAnimationFrame(next) : 0
    }
    this.frame = requestAnimationFrame(next)
  }

  show() {
    this.began = 1
    this.draw(this.began + this.total + LEAVE_MS)
  }

  stop() {
    cancelAnimationFrame(this.frame)
    this.frame = 0
  }

  private draw(now: number) {
    const g = this.canvas.getContext('2d'), k = this.kept.getContext('2d'), t = now - this.began, sheet = (c: CanvasRenderingContext2D) =>
      c.setTransform(this.scale, 0, 0, this.scale, -VIEW.x * this.scale, -this.top * this.scale)
    if (!g || !k) return
    sheet(k)
    while (this.finished < this.strokes.length && t >= this.strokes[this.finished].starts + this.strokes[this.finished].takes) drawStroke(k, this.strokes[this.finished++].stroke, 0, 1)
    g.setTransform(1, 0, 0, 1, 0, 0)
    g.clearRect(0, 0, this.canvas.width, this.canvas.height)
    g.drawImage(this.kept, 0, 0)
    sheet(g)
    const now_ = this.strokes[this.finished]
    if (now_ && t > now_.starts) drawStroke(g, now_.stroke, 0, ease((t - now_.starts) / now_.takes))
    if (t < this.total + LEAVE_MS) this.fly(g, t, now)
  }

  /** The plane: on the line that is being drawn, on its way to the next one, or leaving. */
  private fly(g: CanvasRenderingContext2D, t: number, now: number) {
    const lines = this.strokes.flatMap(({ stroke, starts, takes }) => isLine(stroke) ? [{ p: stroke.p, size: stroke.small ? .82 : 1, starts, ends: starts + takes }] : [])
    const on = lines.find(line => t >= line.starts && t < line.ends)
    if (on) return this.flight.to(g, on.p[Math.round(ease((t - on.starts) / (on.ends - on.starts)) * (on.p.length - 1))], now, { size: on.size })
    const last = lines.findLast(line => t >= line.ends), next = lines.find(line => t < line.starts)
    if (!last) return
    const [x, y] = last.p[last.p.length - 1]
    if (next) {
      const gap = next.starts - last.ends, f = ease(Math.min(1, (t - last.ends) / Math.max(1, gap))), [nx, ny] = next.p[0], air = gap > 150
      const up = air ? Math.min(60, Math.hypot(nx - x, ny - y) * .2) * Math.sin(f * Math.PI) : 0
      return this.flight.to(g, [x + (nx - x) * f, y + (ny - y) * f - up], now, { size: next.size, air })
    }
    const f = (t - last.ends) / LEAVE_MS
    if (f < 1) this.flight.to(g, [x + 330 * f * f + 40 * f, y + 46 * Math.sin(f * 3) - 290 * f * f], now, { alpha: f < .55 ? 1 : 0, air: true })
  }
}
