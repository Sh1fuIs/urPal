/**
 * The drawing that goes with an answer (backend/drawing.py decides on it): words in, lines out. One layout for each kind, on a sheet
 * 960 wide, of which 44 to 916 is used. The small ready drawings are from Google's Quick, Draw! (CC BY 4.0) and a few are our own
 * (quickdraw.json: strokes as [xs, ys], or an SVG path). picture-canvas.ts draws the lines one after the other.
 */
export type Kind = 'steps' | 'cycle' | 'compare' | 'amounts' | 'change' | 'parts' | 'tree' | 'timeline' | 'overlap' | 'scene'
export type Item = {
  words: string; more?: string; number?: number; unit?: string; under?: string; cells?: string[]; best?: boolean; drawing?: string
  x?: number; y?: number; size?: number; to?: string[]
}
export type Picture = { kind: Kind; title: string; items: Item[]; rows?: string[] }
export type Box = Record<string, string | number[][][]>

export type Point = [x: number, y: number]
export type Colour = 'main' | 'second' | 'good' | 'bad' | 'ink'
/** One line. n: how long it is. small: part of a ready drawing. band: a wide, light stripe. */
export type Line = { p: Point[]; n: number; w: number; c: Colour; small?: boolean; band?: boolean }
export type Words = { t: string; x: number; y: number; n: number; size: number; c: Colour; mid: boolean }
export type Stroke = Line | Words

type LineStyle = Partial<Pick<Line, 'w' | 'c' | 'small'>>
type WordStyle = { max?: number; size?: number; rows?: number; c?: Colour; left?: boolean }

export const HAND = '"Segoe Print","Ink Free","Segoe UI",cursive'

let box: Box = {}
export const openBox = (drawings: Box) => { box = drawings }

// ---- lines
let probe: SVGPathElement | undefined
/** An SVG path as lines of points, about 4 apart. */
function line(d: string, style: LineStyle = {}): Line[] {
  const path = probe ??= document.createElementNS('http://www.w3.org/2000/svg', 'path')
  return d.split(/(?=M)/).filter(part => part.trim()).map(part => {
    path.setAttribute('d', part)
    const n = path.getTotalLength(), steps = Math.max(2, Math.ceil(n / 4))
    const p = Array.from({ length: steps + 1 }, (_, i): Point => { const at = path.getPointAtLength(n * i / steps); return [at.x, at.y] })
    return { p, n, w: 5, c: 'main', ...style }
  })
}
const through = (p: Point[], style?: LineStyle) => line('M' + p.map(at => at.map(v => v.toFixed(1)).join(' ')).join('L'), style)
/** Round something, as a hand does it: a bit too far, and not quite even. */
function oval(cx: number, cy: number, rx: number, ry: number, style?: LineStyle) {
  const soft = (v: number) => Math.sign(v) * Math.abs(v) ** .72
  return through(Array.from({ length: 91 }, (_, i): Point => {
    const a = (-125 + i / 90 * 402) * Math.PI / 180, wobble = 1 + .035 * Math.sin(a * 2.3) + (i / 90 - .5) * .09
    return [cx + rx * wobble * soft(Math.cos(a)), cy + ry * wobble * soft(Math.sin(a))]
  }), style)
}
const dot = (cx: number, cy: number, r: number, style?: LineStyle) => oval(cx, cy, r, r, { w: 4, ...style })
const head = (x: number, y: number, a: number, style?: LineStyle) => {
  const side = (turn: number): Point => [x - 16 * Math.cos(a + turn), y - 16 * Math.sin(a + turn)]
  return through([side(.55), [x, y], side(-.55)], style)
}
function arrow(x: number, y: number, x2: number, y2: number, bend: number, style?: LineStyle) {
  const mx = (x + x2) / 2 - (y2 - y) * bend, my = (y + y2) / 2 + (x2 - x) * bend
  return [...line(`M${x} ${y}Q${mx} ${my} ${x2} ${y2}`, style), ...head(x2, y2, Math.atan2(y2 - my, x2 - mx), style)]
}
/** A line through these points with an arrow's head at its end. */
function tip(p: Point[], style?: LineStyle) {
  const end = p[p.length - 1], before = p[Math.max(0, p.length - 6)]
  return [...through(p, style), ...head(end[0], end[1], Math.atan2(end[1] - before[1], end[0] - before[0]), style)]
}
const band = (x: number, y: number, w: number, h: number, c: Colour = 'main'): Line[] =>
  [{ p: Array.from({ length: 60 }, (_, i): Point => [x + w * i / 59, y + h / 2 + Math.sin(i / 9) * 1.5]), n: w * .6, w: h, c, band: true }]

// ---- words
let pen: CanvasRenderingContext2D | null | undefined
function wide(text: string, size: number) {
  pen ??= document.createElement('canvas').getContext('2d')
  if (!pen) return text.length * size * .6
  pen.font = `600 ${size}px ${HAND}`
  return pen.measureText(text).width
}
/** The words on as few rows as they need, smaller when they're too long. */
function fit(text: string | undefined, max: number, size: number, rows = 2) {
  const all = (text ?? '').trim().split(/\s+/)
  for (let z = size; ; z--) {
    const lines = ['']
    for (const word of all) {
      const last = lines[lines.length - 1], longer = `${last} ${word}`.trim()
      if (last && wide(longer, z) > max) lines.push(word)
      else lines[lines.length - 1] = longer
    }
    if (z <= 11 || (lines.length <= rows && lines.every(row => wide(row, z) <= max))) {
      return { lines, z, w: Math.max(...lines.map(row => wide(row, z))), h: lines.length * z * 1.35 }
    }
  }
}
function put(cx: number, cy: number, text: string | number | undefined, { max = 160, size = 22, rows = 2, c = 'ink', left = false }: WordStyle = {}): Words[] {
  const t = String(text ?? '').trim()
  if (!t) return []
  const { lines, z, h } = fit(t, max, size, rows)
  return lines.map((row, i) => ({ t: row, x: cx, y: cy - h / 2 + z * 1.02 + i * z * 1.35, n: row.length * 9, size: z, c, mid: !left }))
}
const title = (text: string) => put(480, 104, text, { max: 740, size: 23, rows: 1, c: 'main' })
const amount = (item: Item) => (item.number ?? 0).toLocaleString('en-US') + (item.unit === '%' ? '%' : item.unit ? ` ${item.unit}` : '')

// ---- the ready drawings
function ready(name: string | undefined) {
  const n = (name ?? '').trim().toLowerCase()
  return Object.hasOwn(box, n) ? box[n] : Object.hasOwn(box, n.replace(/s$/, '')) ? box[n.replace(/s$/, '')] : undefined
}
const has = (item: Item) => !!ready(item.drawing)
/** One of them, size high, its middle at cx, cy. */
function doodle(name: string | undefined, cx: number, cy: number, size: number, c: Colour = 'main'): Line[] {
  const drawing = ready(name)
  if (!drawing) return []
  const strokes: Point[][] = typeof drawing === 'string' ? line(drawing).map(({ p }) => p.filter((_, i) => i % 2 === 0 || i === p.length - 1))
    : drawing.map(([xs, ys]) => xs.map((x, i): Point => [x, ys[i]]))
  const xs = strokes.flat().map(at => at[0]), ys = strokes.flat().map(at => at[1])
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys)
  const scale = Math.min(size * 1.25 / (x1 - x0 || 1), size / (y1 - y0 || 1))
  return strokes.filter(stroke => stroke.length > 1).flatMap(stroke => {
    const p = stroke.map(([x, y]): Point => [cx + (x - (x0 + x1) / 2) * scale, cy + (y - (y0 + y1) / 2) * scale])
    const at = (x: number, y: number) => `${x.toFixed(1)} ${y.toFixed(1)}`
    let d = `M${at(...p[0])}`
    for (let i = 1; i < p.length - 1; i++) {  // soft bends become curves, real corners stay
      const [a, b, e] = [p[i - 1], p[i], p[i + 1]], ax = b[0] - a[0], ay = b[1] - a[1], bx = e[0] - b[0], by = e[1] - b[1]
      d += Math.abs(Math.atan2(ax * by - ay * bx, ax * bx + ay * by)) < 1.05 ? `Q${at(...b)} ${at((b[0] + e[0]) / 2, (b[1] + e[1]) / 2)}` : `L${at(...b)}`
    }
    return line(`${d}L${at(...p[p.length - 1])}`, { w: Math.max(2.2, Math.min(4, 1.5 + size / 45)), c, small: true })
  })
}

/** How far along a line from the middle of a box to dx, dy its edge is, as a part of that line. */
const edge = (dx: number, dy: number, w: number, h: number) => 1 / Math.max(Math.abs(dx) / w, Math.abs(dy) / h, 1e-9)
const cap = (from: number, value: number, to: number) => Math.max(from, Math.min(to, value))

const LAYOUTS: Record<Kind, (p: Picture) => Stroke[]> = {
  steps({ items, title: name }) {
    const n = items.length, across = n <= 4 ? n : Math.ceil(n / 2), two = n > 4, cw = 812 / across, drawn = items.some(has)
    const z = !drawn ? 50 : two ? 74 : Math.min(116, cw - 78), out: Stroke[] = title(name)
    const at = (i: number): Point => {  // the second row goes back from right to left
      const back = i >= across
      return [74 + cw * ((back ? 2 * across - 1 - i : i) + .5), two ? (back ? 338 : 164) : 222]
    }
    const half = (i: number) => has(items[i]) ? z * .62 + 8 : 34
    items.forEach((item, i) => {
      const [x, y] = at(i)
      if (i) {
        const [px, py] = at(i - 1), way = x > px ? 1 : -1
        out.push(...(py === y ? arrow(px + way * half(i - 1), py, x - way * half(i), y, -.1 * way, { c: 'second', w: 4 })
          : arrow(px, py + z / 2 + 54, x, y - z / 2 - 10, -.05, { c: 'second', w: 4 })))
      }
      out.push(...(has(item) ? doodle(item.drawing, x, y, z) : [...dot(x, y, 23), ...put(x, y, i + 1)]),
        ...put(x, y + z / 2 + (two ? 26 : 38), (has(item) ? `${i + 1}. ` : '') + item.words, { max: cw - 20, size: two ? 19 : 22 }),
        ...put(x, y + z / 2 + (two ? 58 : 84), item.more, { max: cw - 26, size: 16, rows: 1 }))
    })
    return out
  },

  cycle({ items, title: name }) {
    const n = items.length, X = 480, Y = 278, z = 72, rx = n > 4 ? 300 : 285, out: Stroke[] = []
    const sizes = items.map(item => {
      const text = fit(item.words, 180, 21), drawn = has(item)
      return { text, drawn, w: Math.max(text.w, drawn ? z * 1.25 : 0) / 2 + 16, h: (text.h + (drawn ? z + 6 : 0)) / 2 + 10 }
    })
    const ry = Math.min(138, 192 - Math.max(...sizes.map(size => size.h)))
    const spots = sizes.map((size, i) => { const a = (-90 + i * 360 / n) * Math.PI / 180; return { ...size, a, x: X + rx * Math.cos(a), y: Y + ry * Math.sin(a) } })
    items.forEach((item, i) => {
      const spot = spots[i], way: Point[] = []
      out.push(...(spot.drawn ? doodle(item.drawing, spot.x, spot.y - spot.h + 10 + z / 2, z) : []),
        ...put(spot.x, spot.drawn ? spot.y + spot.h - 10 - spot.text.h / 2 : spot.y, item.words, { max: 180, size: 21 }))
      for (let j = 0; j <= 160; j++) {  // round to the next one, as far as nothing is in the way
        const a = spot.a + Math.PI * 2 / n * j / 160, x = X + rx * Math.cos(a), y = Y + ry * Math.sin(a)
        if (spots.every(other => Math.abs(x - other.x) > other.w || Math.abs(y - other.y) > other.h)) way.push([x, y])
      }
      if (way.length > 8) out.push(...tip(way, { c: 'second' }))
    })
    return [...out, ...put(X, Y + (n === 3 ? 22 : 0), name, { max: 240, size: 22, c: 'main' })]
  },

  compare({ items, title: name, rows = [] }) {
    const n = items.length, m = Math.max(rows.length, ...items.map(item => item.cells?.length ?? 0)), drawn = items.some(has)
    const note = !drawn && items.some(item => item.more), left = rows.length ? 140 : 0, cw = (812 - left) / n, x = (i: number) => 74 + left + cw * (i + .5)
    const y0 = drawn ? 272 : note ? 232 : 206, rh = Math.min(68, (458 - y0) / Math.max(1, m)), end = m ? y0 + rh * m : drawn ? 440 : 400
    const nameY = drawn ? (m ? 238 : 378) : m ? 166 : 270, out: Stroke[] = title(name), colour = (i: number): Colour => i % 2 ? 'second' : 'main'
    items.forEach((item, i) => { if (item.best) out.push(...band(x(i) - cw / 2 + 8, 128, cw - 16, end - 132, 'good')) })
    items.forEach((item, i) => {
      out.push(...doodle(item.drawing, x(i), m ? 172 : 236, m ? 84 : 170, colour(i)),
        ...put(x(i), nameY, item.words, { max: cw - 28, size: m ? 23 : 30, rows: drawn || m ? 1 : 2, c: colour(i) }))
      if (note) out.push(...put(x(i), 202, item.more, { max: cw - 20, size: 16, rows: 1 }))
      if (i || left) out.push(...line(`M${x(i) - cw / 2} 136C${x(i) - cw / 2 + 4} 220 ${x(i) - cw / 2 - 3} 300 ${x(i) - cw / 2} ${end}`, { w: 3 }))
    })
    if (m) out.push(...line(`M80 ${y0 - 8}C300 ${y0 - 12} 640 ${y0 - 4} 880 ${y0 - 9}`, { w: 3 }))
    rows.forEach((row, j) => out.push(...put(74 + left / 2, y0 + rh * (j + .5), row, { max: left - 16, size: 18 })))
    items.forEach((item, i) => item.cells?.forEach((cell, j) => out.push(...put(x(i), y0 + rh * (j + .5), cell, { max: cw - 28, size: 20 }))))
    return out
  },

  amounts(p) {
    const { items } = p
    if (!items.some(item => item.number)) return LAYOUTS.parts(p)
    const n = items.length, most = Math.max(...items.map(item => Math.abs(item.number ?? 0)), 1e-9), rh = Math.min(78, 336 / n), drawn = items.some(has)
    const y0 = 130 + (336 - rh * n) / 2, from = drawn ? 164 : 76, bar = from + (drawn ? 162 : 208), long = drawn ? 380 : 430, out: Stroke[] = title(p.title)
    items.forEach((item, i) => {
      const y = y0 + rh * (i + .5), h = Math.min(40, rh - 16), w = Math.max(8, long * Math.abs(item.number ?? 0) / most), c: Colour = item.best ? 'good' : 'main'
      out.push(...doodle(item.drawing, 112, y, Math.min(58, rh - 16), 'second'), ...put(from, y, item.words, { left: true, max: bar - from - 12, size: 22 }),
        ...line(`M${bar} ${y - h / 2}L${bar + w} ${y - h / 2 + 1}L${bar + w - 1} ${y + h / 2}L${bar} ${y + h / 2 - 1}Z`, { c, w: 4 }),
        ...band(bar + 2, y - h / 2 + 2, w - 4, h - 4, c), ...put(bar + w + 16, y, amount(item), { left: true, max: 906 - bar - long - 16, size: 22, rows: 1 }))
    })
    return out
  },

  change({ items, title: name }) {
    const n = items.length, values = items.map(item => item.number ?? 0), low = Math.min(0, ...values), high = Math.max(...values, low + 1e-9)
    const at = items.map((_, i): Point => [150 + 670 * (n > 1 ? i / (n - 1) : .5), 404 - 215 * (values[i] - low) / (high - low)])
    const out: Stroke[] = [...title(name), ...line('M96 140L96 418L874 418', { w: 3, c: 'ink' })]
    const way = at.map(([x, y], i) => i ? `C${(at[i - 1][0] + x) / 2} ${at[i - 1][1]} ${(at[i - 1][0] + x) / 2} ${y} ${x} ${y}` : `M${x} ${y}`).join('')
    out.push(...line(way, { w: 6 }))  // one colour: whether up is good depends on what it is
    items.forEach((item, i) => out.push(...put(at[i][0], at[i][1] - 26, amount({ ...item, unit: item.unit === '%' ? '%' : '' }), { max: 110, size: 19, rows: 1 }),
      ...put(at[i][0], 442, item.more || item.words, { max: 670 / Math.max(1, n - 1) - 8, size: 18, rows: 1 })))
    return out
  },

  parts({ items, title: name }) {
    const all = new Set(items.map(item => item.words)), own = items.filter(item => !item.under || !all.has(item.under) || item.under === item.words)
    const n = own.length, X = 480, Y = 284, mid = fit(name, 170, 23), out: Stroke[] = [...oval(X, Y, mid.w / 2 + 34, mid.h / 2 + 24), ...put(X, Y, name, { max: 170, size: 23, c: 'main' })]
    own.forEach((item, i) => {
      const a = (-90 + (n % 2 ? 0 : 180 / n) + i * 360 / n) * Math.PI / 180, cos = Math.cos(a), drawn = has(item)
      const x = X + 318 * (Math.abs(cos) < 1e-6 ? 0 : Math.sign(cos) * Math.abs(cos) ** .35)
      const y = Y + (n < 3 ? 0 : (n === 3 ? 140 : 152) * (n === 5 && i > 1 && i < 4 ? .92 : 1)) * Math.sin(a)
      const kids = items.filter(kid => kid !== item && kid.under === item.words).map(kid => kid.words).join(', '), text = fit(item.words, 190, 21, drawn ? 1 : 2)
      const dx = x - X, dy = y - Y, start = edge(dx, dy, mid.w / 2 + 42, mid.h / 2 + 32), end = 1 - edge(dx, dy, Math.max(text.w / 2, drawn ? 42 : 0) + 12, drawn ? 54 : text.h / 2 + 8)
      if ((end - start) * Math.hypot(dx, dy) > 14) {
        const half = (start + end) / 2
        out.push(...line(`M${X + dx * start} ${Y + dy * start}Q${X + dx * half - dy * .05} ${Y + dy * half + dx * .05} ${X + dx * end} ${Y + dy * end}`, { c: 'second', w: 4 }))
      }
      out.push(...doodle(item.drawing, x, y - 16, 62), ...put(x, drawn ? y + 34 : y, item.words, { max: 190, size: 21, rows: drawn ? 1 : 2 }),
        ...put(x, y + (drawn ? 58 : text.h / 2 + 16), kids, { max: 240, size: 16, rows: 1 }))
    })
    return out
  },

  tree({ items, title: name }) {
    type Node = Item & { kids: Node[]; at: number; deep: number; seen?: boolean }
    const nodes: Node[] = items.map(item => ({ ...item, kids: [], at: 0, deep: 0 })), by = new Map(nodes.map(node => [node.words, node])), top: Node[] = []
    for (const node of nodes) { const over = node.under ? by.get(node.under) : undefined; (over && over !== node ? over.kids : top).push(node) }
    const root: Node = top.length === 1 ? top[0] : { words: name, kids: top, at: 0, deep: 0 }, out: Stroke[] = top.length === 1 ? title(name) : []
    let leaves = 0, deepest = 0
    const walk = (node: Node, deep: number) => {  // under each other, never in a circle
      node.seen = true
      node.deep = deep
      deepest = Math.max(deepest, deep)
      node.kids = node.kids.filter(kid => !kid.seen)
      node.kids.forEach(kid => walk(kid, deep + 1))
      node.at = node.kids.length ? node.kids.reduce((sum, kid) => sum + kid.at, 0) / node.kids.length : leaves++
    }
    walk(root, 0)
    const cw = 820 / Math.max(1, leaves), one = leaves < 2, low = !one && nodes.some(node => !node.kids.length && has(node)), z = deepest > 2 ? 21 : 23
    const y = (deep: number) => 152 + deep * Math.min(low ? 112 : 130, (low ? 216 : 284) / Math.max(1, deepest))
    const beside = Math.max(...items.map(item => fit(item.words, 230, z, 1).w)) / 2 + 72
    const go = (node: Node, from?: Point) => {
      const x = 70 + cw * (node.at + .5), at = y(node.deep), ringed = node.kids.length > 0 || one
      const max = node.kids.length ? Math.min(230, cw * Math.max(1.6, node.kids.length) - 40) : one ? 230 : cw - 14, text = fit(node.words, max, z, ringed ? 1 : 2)
      if (from) {
        const end = at - text.h / 2 - (ringed ? 14 : 5), half = (from[1] + end) / 2
        out.push(...line(`M${from[0]} ${from[1]}C${from[0]} ${half} ${x} ${half} ${x} ${end}`, { c: 'second', w: 4 }))
      }
      if (ringed) out.push(...oval(x, at, text.w / 2 + 24, text.h / 2 + 11, { w: 4 }))
      out.push(...put(x, at, node.words, { max, size: z, rows: ringed ? 1 : 2 }))
      if (one) out.push(...doodle(node.drawing, x - beside, at, 52))
      else if (!node.kids.length) out.push(...doodle(node.drawing, x, at + text.h / 2 + 38, Math.min(60, cw / 1.35)))
      node.kids.forEach(kid => go(kid, [x, at + text.h / 2 + 15]))
    }
    go(root)
    return out
  },

  timeline({ items, title: name }) {
    const n = items.length, gap = 760 / n, Y = 288
    const out: Stroke[] = [...title(name), ...tip(Array.from({ length: 60 }, (_, i): Point => [72 + i * 13.8, Y + Math.sin(i / 8) * 2.5]), { c: 'second' })]
    items.forEach((item, i) => {
      const x = 84 + gap * (i + .5), side = i % 2 ? 1 : -1, max = n > 3 ? Math.min(210, gap * 1.75) : gap - 20, c: Colour = item.best ? 'good' : 'main', drawn = has(item)
      out.push(...dot(x, Y, 9, { w: 5, c }), ...put(x, Y + side * 36, item.more, { max: Math.min(max, gap * 1.5), size: 18, rows: 1, c }),
        ...put(x, Y + side * (drawn ? 68 : 78), item.words, { max, size: 21, rows: drawn ? 1 : 2 }), ...doodle(item.drawing, x, Y + side * 122, 64))
    })
    return out
  },

  overlap({ items, title: name }) {
    const [one = '', two = ''] = [...new Set(items.map(item => item.under ?? '').filter(under => under && !/^both$/i.test(under)))]
    const out: Stroke[] = [...title(name), ...oval(352, 308, 226, 127), ...oval(608, 308, 226, 127, { c: 'second' }), ...put(236, 148, one, { max: 220, size: 24, c: 'main', rows: 1 }),
      ...put(724, 148, two, { max: 220, size: 24, c: 'second', rows: 1 }), ...doodle(one, 226, 268, 118), ...doodle(two, 734, 268, 118, 'second')]
    const list = (belongs: (under: string) => boolean, x: number, drawn: boolean) => items.filter(item => belongs(item.under ?? '')).forEach((item, i, all) =>
      out.push(...put(x, (drawn ? 372 : 308) + (i - (all.length - 1) / 2) * (drawn ? 34 : 62), item.words, { max: drawn ? 160 : 178, size: drawn ? 19 : 21, rows: drawn ? 1 : 2 })))
    list(under => under === one, 228, !!ready(one))
    list(under => /^both$/i.test(under), 480, false)
    list(under => under === two, 732, !!ready(two))
    return out
  },

  /** Things in a place, where Gemini put them, pushed apart until nothing covers anything. */
  scene({ items, title: name }) {
    const out: Stroke[] = title(name)
    const spots = items.map(item => {
      const s = cap(9, item.size || 20, 34) * 5.4, text = fit(item.words, 190, 20), drawn = has(item), note = item.more ? 22 : 0
      return { item, s, text, drawn, note, x: 80 + (item.x ?? 50) * 8, y: 128 + (item.y ?? 28) * 5.8, w: Math.max(drawn ? s * 1.1 : 0, text.w) / 2 + 14, h: ((drawn ? s + 6 : 0) + text.h + note) / 2 + 8 }
    })
    const linked = (a: Item, b: Item) => a.to?.includes(b.words) || b.to?.includes(a.words)
    for (let round = 0; round < 140; round++) {
      spots.forEach((a, i) => {
        for (const b of spots.slice(0, i)) {
          const dx = a.x - b.x || 1, dy = a.y - b.y || .1, ox = a.w + b.w + (linked(a.item, b.item) ? 92 : 26) - Math.abs(dx), oy = a.h + b.h + 8 - Math.abs(dy)
          if (ox <= 0 || oy <= 0) continue
          if (ox < oy * 1.7) { a.x += Math.sign(dx) * ox / 2; b.x -= Math.sign(dx) * ox / 2 } else { a.y += Math.sign(dy) * oy / 2; b.y -= Math.sign(dy) * oy / 2 }
        }
        a.x = cap(66 + a.w, a.x, 894 - a.w)
        a.y = cap(126 + a.h, a.y, 470 - a.h)
      })
    }
    const top = Math.min(...spots.map(spot => spot.y - spot.h)), right = Math.max(...spots.map(spot => spot.x + spot.w)), left = Math.min(...spots.map(spot => spot.x - spot.w))
    for (const spot of spots) { spot.y += 130 - top; spot.x += 480 - (left + right) / 2 }
    for (const { item, x, y, h, s, text, drawn, note } of spots) {
      out.push(...(drawn ? doodle(item.drawing, x, y - h + 8 + s / 2, s, /^(earth|sea|water drop|rain|cloud|gear)$/i.test(item.drawing ?? '') ? 'second' : 'main') : []),
        ...put(x, y + h - 8 - note - text.h / 2, item.words, { max: 190, size: 20 }), ...put(x, y + h - 18, item.more, { max: 220, size: 15, rows: 1 }))
    }
    for (const a of spots) {
      for (const b of spots.filter(other => other !== a && a.item.to?.includes(other.item.words))) {
        const dx = b.x - a.x, dy = b.y - a.y, start = edge(dx, dy, a.w, a.h) + .02, end = 1 - edge(dx, dy, b.w, b.h) - .02
        if (end - start > .04) out.push(...arrow(a.x + dx * start, a.y + dy * start, a.x + dx * end, a.y + dy * end, .06, { w: 4 }))
      }
    }
    return out
  },
}

export const layOut = (picture: Picture) => LAYOUTS[picture.kind](picture)
