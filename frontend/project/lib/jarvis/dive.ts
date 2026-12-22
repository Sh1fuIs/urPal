import { clamp, drawKoi, follow, LOOKS, mix, newKoi, place, smooth, type PondLook } from './koi-pond'
import type { Place } from './free-place'

/** The island goes under with a splash, its koi swims off with a wake behind it, and it comes up in another place. */
const UNDER_MS = 210   // until it's gone from where it was
const RISE_MS = 420    // coming up again
const WAKE_S = .62     // how long the wake stays on the water
const TAIL_MS = 380    // the last rings, after it's up
const PAD = 90         // room round the way for the splashes
const SMALLEST = .1

const rgb = ([r, g, b]: number[], alpha: number) => `rgba(${[r, g, b].map(v => Math.round(clamp(v) * 255)).join(',')},${alpha.toFixed(3)})`
const chance = (i: number) => { const v = Math.sin(i * 91.7) * 43758.5453; return v - Math.floor(v) }

/** Rings that spread and drops that fly up and fall back, t seconds after it. */
function splash(pen: CanvasRenderingContext2D, x: number, y: number, t: number, look: PondLook) {
  if (t < 0 || t > .75) return
  const [, , left, right] = LOOKS[look].colours
  for (const [late, far] of [[0, 1], [.09, .72], [.18, .46]]) {
    const age = clamp((t - late) / .5)
    if (age <= 0 || age >= 1) continue
    const reach = 14 + (1 - (1 - age) ** 3) * 74 * far
    for (const [wide, colour] of [[5.5 * (1 - age) + 1, rgb(right, .75 * (1 - age))], [2.4 * (1 - age) + .4, `rgba(255,246,232,${(.95 * (1 - age)).toFixed(3)})`]] as const) {
      pen.beginPath()
      pen.ellipse(x, y, reach, reach * .5, 0, 0, Math.PI * 2)
      pen.lineWidth = wide
      pen.strokeStyle = colour
      pen.stroke()
    }
  }
  for (let i = 0; i < 16; i++) {
    const side = (i / 15 - .5) * 2, up = 150 + 190 * chance(i) * (1.15 - Math.abs(side))
    const dx = side * (60 + 90 * chance(i + 40)) * t * 1.7, dy = -up * t + 620 * t * t
    if (dy > 14) continue  // back in the water
    const big = (2.2 + 3.4 * chance(i + 7)) * (1 - t * .7)
    pen.beginPath()
    pen.ellipse(x + dx, y + dy, big * .82, big * 1.12, side * .5, 0, Math.PI * 2)
    pen.fillStyle = rgb(i % 2 ? left : right, .95)
    pen.fill()
    pen.beginPath()
    pen.arc(x + dx - big * .25, y + dy - big * .35, big * .32, 0, Math.PI * 2)
    pen.fillStyle = 'rgba(255,250,240,.95)'
    pen.fill()
  }
}

type Wake = { x: number; y: number; nx: number; ny: number; age: number }[]
/** The koi's wake: narrow and bright at the koi, wider and fainter behind it. */
function drawWake(pen: CanvasRenderingContext2D, trail: Wake, fade: number, look: PondLook) {
  const { colours } = LOOKS[look], wide = (age: number) => 5 + 40 * (1 - Math.exp(-age * 3.2))
  const head = trail[0], tail = trail[trail.length - 1]
  const paint = (colour: number[], alpha: number) => {
    const run = pen.createLinearGradient(head.x, head.y, tail.x + .1, tail.y)
    run.addColorStop(0, rgb(colour, alpha * fade)); run.addColorStop(.35, rgb(colour, alpha * .85 * fade)); run.addColorStop(.7, rgb(colour, alpha * .4 * fade)); run.addColorStop(1, rgb(colour, 0))
    return run
  }
  const edge = (side: number) => trail.map(p => [p.x + p.nx * wide(p.age) * side, p.y + p.ny * wide(p.age) * side])
  const one = edge(1), other = edge(-1)
  pen.beginPath()
  one.forEach(([x, y], i) => i ? pen.lineTo(x, y) : pen.moveTo(x, y))
  other.reverse().forEach(([x, y]) => pen.lineTo(x, y))
  pen.closePath()
  pen.fillStyle = paint(mixed(colours[2], colours[3], .5), 1)
  pen.fill()
  for (const side of [one, other]) {
    pen.beginPath()
    side.forEach(([x, y], i) => i ? pen.lineTo(x, y) : pen.moveTo(x, y))
    pen.lineWidth = 2.4
    pen.strokeStyle = paint([1, .965, .91], .95)
    pen.stroke()
  }
  trail.forEach((p, i) => {  // foam
    const out = (chance(i * 3 + Math.floor(p.x / 40)) - .5) * 1.5 * wide(p.age), big = (1 + 2.2 * chance(i + 3)) * (1 - p.age / WAKE_S)
    if (big <= .2) return
    pen.beginPath()
    pen.arc(p.x + p.nx * out, p.y + p.ny * out, big, 0, Math.PI * 2)
    pen.fillStyle = `rgba(255,248,236,${(.9 * fade).toFixed(3)})`
    pen.fill()
  })
}

/** The graphics card's first splash takes 0.15 s to get ready: done once while nothing happens, on a canvas nobody sees. */
export function warmDive(look: PondLook) {
  const canvas = document.createElement('canvas'), pen = canvas.getContext('2d')
  if (!pen) return
  canvas.width = 320; canvas.height = 240
  Object.assign(canvas.style, { position: 'fixed', left: '0', bottom: '0', opacity: '.01', pointerEvents: 'none' })
  document.body.appendChild(canvas)
  const koi = newKoi()[0]
  place(koi, 160, 120, 0)
  drawWake(pen, Array.from({ length: 20 }, (_, i) => ({ x: 160 - i * 6, y: 120, nx: 0, ny: 1, age: i / 32 })), 1, look)
  drawKoi(pen, koi, false)
  splash(pen, 160, 120, .2, look)
  window.setTimeout(() => canvas.remove(), 300)
}

/** Moves the island (its mover) from one place to another. It's in its new place when this ends, whatever happens. */
export async function dive(mover: HTMLElement, from: Place, to: Place, look: PondLook) {
  const put = (at: Place, scale = 1) => `translate(${at[0]}px, ${at[1]}px)${scale === 1 ? '' : ` scale(${scale})`}`
  const settle = () => { mover.style.transform = to[0] || to[1] ? put(to) : '' }
  const box = mover.getBoundingClientRect()
  const ax = box.left + box.width / 2, ay = box.top + box.height / 2, bx = ax + to[0] - from[0], by = ay + to[1] - from[1]
  const far = Math.hypot(bx - ax, by - ay), root = document.documentElement
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || far < 4) return settle()

  // Under water it bends down a little on a flat way, and swings out on a way down or up.
  const bend: Place = [(ax + bx) / 2 + (by - ay) * .22, (ay + by) / 2 + Math.min(90, far * .16)]
  const way = (u: number): Place => [(1 - u) ** 2 * ax + 2 * u * (1 - u) * bend[0] + u * u * bx, (1 - u) ** 2 * ay + 2 * u * (1 - u) * bend[1] + u * u * by]
  const swim = clamp(330 + far * .5, 420, 760), start = UNDER_MS * .55, end = start + swim, all = end + Math.max(RISE_MS, 200) + TAIL_MS
  const done = (ms: number) => smooth(clamp((ms - start) / swim)) * .82 + clamp((ms - start) / swim) * .18  // how much of the way

  // Only as big as the way: what's not on it keeps its clicks (Launcher.cs cuts the window to this box and the island).
  const left = Math.max(0, Math.min(ax, bx, bend[0]) - PAD), top = Math.max(0, Math.min(ay, by) - PAD)
  const width = Math.min(window.innerWidth, Math.max(ax, bx, bend[0]) + PAD) - left, height = Math.min(window.innerHeight, Math.max(ay, by, bend[1]) + PAD) - top
  const canvas = document.createElement('canvas'), sharp = Math.min(2, window.devicePixelRatio || 1)
  canvas.className = 'dive-water'
  canvas.width = Math.round(width * sharp); canvas.height = Math.round(height * sharp)
  Object.assign(canvas.style, { left: `${left}px`, top: `${top}px`, width: `${width}px`, height: `${height}px` })
  const pen = canvas.getContext('2d')
  const koi = newKoi()[0], [body, red] = LOOKS[look].koi[0]
  Object.assign(koi, { body, red, long: 118 })
  place(koi, ax, ay, Math.atan2(bend[1] - ay, bend[0] - ax))
  let frame = 0, last = 0
  const began = performance.now()

  function draw(now: number) {
    if (!pen) return
    const ms = now - began, dt = Math.min(.05, (now - (last || now)) / 1000), u = done(ms)
    last = now
    pen.setTransform(sharp, 0, 0, sharp, -left * sharp, -top * sharp)
    pen.clearRect(left, top, width, height)

    const trail: Wake = []
    for (let back = 0; back <= 26; back++) {
      const then = Math.min(ms, end) - back / 26 * WAKE_S * 1000
      if (then < start) break
      const at = done(then), [x, y] = way(at), [px, py] = way(Math.max(0, at - .01)), [qx, qy] = way(Math.min(1, at + .01)), long = Math.hypot(qx - px, qy - py) || 1
      trail.push({ x, y, nx: -(qy - py) / long, ny: (qx - px) / long, age: (ms - then) / 1000 })
    }
    if (trail.length > 2) drawWake(pen, trail, clamp(1 - (ms - end) / (WAKE_S * 620)), look)

    // The koi itself: up out of the first splash, and down into the second one.
    if (ms > start * .8 && ms < end + 60) {
      const [x, y] = way(u), [nx, ny] = way(Math.min(1, u + .02))
      if (nx !== x || ny !== y) koi.turn = Math.atan2(ny - y, nx - x) + Math.sin(koi.beat) * .12
      koi.beat += dt * 26
      koi.size = mix(.45, 1, smooth((ms - start * .8) / 130)) * mix(1, .5, smooth((ms - end + 90) / 150))
      Object.assign(koi, { x, y })
      follow(koi)
      pen.globalAlpha = 1 - smooth((ms - end + 40) / 100)
      drawKoi(pen, koi, false)
      pen.globalAlpha = 1
    }
    splash(pen, ax, ay, (ms - UNDER_MS * .45) / 1000, look)
    splash(pen, bx, by, (ms - end + 70) / 1000, look)
    if (ms < all) frame = requestAnimationFrame(draw)
  }

  root.setAttribute('data-urpal-moving', '')  // the window's shape follows it every frame
  try {
    document.body.appendChild(canvas)
    frame = requestAnimationFrame(draw)
    const under = mover.animate([{ transform: put(from), opacity: 1 }, { opacity: 1, offset: .7 }, { transform: put(from, SMALLEST), opacity: 0 }],
      { duration: UNDER_MS, easing: 'cubic-bezier(.5,0,.85,.5)', fill: 'forwards' })
    await under.finished
    settle()
    const wait = mover.animate([{ transform: put(to, SMALLEST), opacity: 0 }, { transform: put(to, SMALLEST), opacity: 0 }], { duration: Math.max(1, end - 40 - (performance.now() - began)), fill: 'forwards' })
    under.cancel()
    await wait.finished
    const rise = mover.animate([{ transform: put(to, SMALLEST), opacity: 0 }, { opacity: 1, offset: .25 }, { transform: put(to, 1), opacity: 1 }],
      { duration: RISE_MS, easing: 'cubic-bezier(.25,1.45,.45,1)' })
    wait.cancel()
    await rise.finished
    await new Promise(next => window.setTimeout(next, Math.max(0, all - (performance.now() - began))))
  } catch { /* interrupted: it simply is where it goes */ } finally {
    settle()
    cancelAnimationFrame(frame)
    canvas.remove()
    root.removeAttribute('data-urpal-moving')
  }
}

function mixed(a: number[], b: number[], t: number) { return a.map((v, i) => mix(v, b[i], t)) }
