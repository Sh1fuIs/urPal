// The koi water of Fast urPal's island and cards (fast-mode.tsx, pond-card.tsx). The mic button turns into a koi and swims off, and the
// water follows it across the island; when voice is turned off it swims back and is the button again. Two canvases: the water
// (WebGL, a few lines of shader) and what swims on it (2D). The typing box is the same water, shallow and calm: two small koi swim
// past above and below the words, and every letter makes a ring. Nothing is drawn, and nothing runs, while the island is the small orb.

export type PondLook = 'sunset' | 'citrus' | 'tangerine' | 'peach'
/** wait: nobody speaks. talk: words come up. work: urPal does it, the fish swim in a ring. done: the answer. */
export type PondPhase = 'wait' | 'talk' | 'work' | 'done'
type Spot = [x: number, y: number]
type Place = [x: number, y: number, reach: number]
type Colour = [number, number, number]

/** The island while it's a pond, in CSS pixels, its 2.5 px ring included. */
export const POND_SIZE = { width: 400, height: 186 }
/** How long the koi takes back to the button. */
export const KOI_HOME_MS = 760

// Both canvases: wider than any island they're used on, its middle in their middle, its top at their top.
type Room = { wide: number; tall: number; left: number; width: number; height: number }
const ISLAND: Room = { wide: 490, tall: 200, left: 245 - (POND_SIZE.width - 5) / 2, width: POND_SIZE.width - 5, height: POND_SIZE.height - 5 }
const SWIM_MS = 1250        // the koi's way from the button round the pond
const FULL_MS = 1900        // water everywhere by then
const SPREAD_MS = 950       // a new look spreading from where it was picked
const LOUDEST = 4           // the highest level the backend sends (mic.py)
const FRAME_MS = 13         // no more than about 70 pictures a second, whatever the screen can do
const WEAK_MS = 27          // a PC that takes longer than this for a picture gets a simpler pond
const REST_MS = 25000       // a card's or the box's water stands still after this, until it's touched again
const SMALL = .5            // the two koi of the typing box
const LOOK_MS = 2600        // a koi stays with a pointer that doesn't move for this long, then swims on
const LETTER_MS = 90        // the least time between two letters' rings
const TURN = Math.PI * 2
const DARK = '#2f1503'      // the koi of the looks with a dark button

type Look = {
  /** The colours run from top to bottom instead of left to right. */
  down: number
  /** The island's glass left and right (as .fast-look-* in globals.css); the water left and right; its light; its shade under words. */
  colours: [Colour, Colour, Colour, Colour, Colour, Colour]
  /** Each koi: its body and its spots. The first is the button. */
  koi: [string, string][]
  petals: [string, string]
}
export const LOOKS: Record<PondLook, Look> = {
  sunset: {
    down: 0, colours: [[1, .475, .205], [1, .345, .44], [1, .55, .28], [1, .40, .42], [1, .95, .86], [.97, .88, .88]],
    koi: [['#ffffff', '#ea4a1f'], ['#fff4e4', '#ffb03a'], ['#fff4e4', '#d92f1c'], ['#ffd9a6', '#ea4a1f'], ['#fff4e4', '#ffb03a'], ['#fff4e4', '#d92f1c']],
    petals: ['#ffe3cf', '#ffc9b4'],
  },
  citrus: {
    down: 1, colours: [[1, .629, .146], [1, .519, 0], [1, .72, .24], [1, .57, .10], [1, .98, .80], [1.02, 1.07, 1.25]],
    koi: [[DARK, '#ff8a14'], ['#fff6e4', '#f0581a'], ['#fff6e4', '#d8341a'], ['#fff6e4', DARK], ['#ffe9bd', '#f0581a'], ['#fff6e4', '#d8341a']],
    petals: ['#fff4d6', '#ffe8ae'],
  },
  tangerine: {
    down: 0, colours: [[1, .536, .031], [1, .376, .373], [1, .58, .15], [1, .40, .35], [1, .93, .76], [.96, .87, .84]],
    koi: [[DARK, '#ff8a14'], ['#fff4e4', '#ffb03a'], ['#fff4e4', '#cf2a1a'], ['#ffd9a6', '#e8461c'], ['#fff4e4', DARK], ['#fff4e4', '#cf2a1a']],
    petals: ['#ffe7c4', '#ffcfa8'],
  },
  peach: {
    down: 0, colours: [[1, .576, .168], [1, .436, .521], [1, .68, .38], [1, .53, .58], [1, .97, .90], [1.02, 1.07, 1.10]],
    koi: [['#ffffff', '#f0603a'], ['#fff6ea', '#ff9a3c'], ['#fff6ea', '#e8466a'], ['#ffe6cf', '#f0603a'], ['#fff6ea', '#ff9a3c'], ['#fff6ea', '#e8466a']],
    petals: ['#fff0ea', '#ffdcdc'],
  },
}

// Glass where it's dry, water where it's wet, a cream line between them. drops: where words land (x, y, seconds ago). wet: the
// round places the water has reached, melted into one. colours: the look now, then the one before; spread: the circle between them.
const SHADER = `#version 300 es
precision highp float;
out vec4 result;
uniform vec2 size, glassSize, down;
uniform float time, flow, scale, calmness, shallow, tiny;
uniform vec3 drops[4], wet[8], colours[12], spread;
uniform vec4 words;
const vec3 CREAM = vec3(1., .95, .86);
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y);
}
float melt(float a, float b, float k) { float h = max(k - abs(a - b), 0.) / k; return min(a, b) - h * h * k * .25; }
// Light through moving water; still and a little darker behind the words, so they stay easy to read.
float calm(vec2 q) { return calmness * (1. - smoothstep(.32, 1., length((q - words.xy) / (words.zw + vec2(66., 34.))))); }
float light(vec2 q) {
  vec2 p = mod(q * .0142, 6.28318) - 250., s = p;
  float t = flow * .26 + 23., k = 1.;
  for (int j = 0; j < 5; j++) {
    float m = t * (1. - 3.5 / float(j + 1));
    s = p + vec2(cos(m - s.x) + sin(m + s.y), sin(m - s.y) + cos(m + s.x));
    k += 1. / length(vec2(p.x / (sin(s.x + m) / .005), p.y / (cos(s.y + m) / .005)));
  }
  return pow(abs(1.17 - pow(k / 5., 1.4)), 8.);
}
vec3 water(vec2 q, int i, float shine, float wave) {
  vec3 c = mix(colours[i + 2], colours[i + 3], clamp((q.x - 35.) / 420. * .8 + q.y / size.y * .3, 0., 1.));
  c *= .93 + .10 * noise(q * .02 + flow * .05);
  float still = calm(q);
  c = mix(c, colours[i + 4], clamp(shine * .42 * (1. - still * .9), 0., .5)) + wave * vec3(.07, .09, .08);
  return mix(c, c * colours[i + 5], still);
}
// Where the pond isn't: the island's own glass, and in the typing box shallow water under it.
vec3 glass(vec2 q, int i, float isDown, float shine, float wave) {
  vec3 c = mix(colours[i], colours[i + 1], clamp(mix((q.x - size.x * .5) / glassSize.x + .5, q.y / glassSize.y, isDown), 0., 1.));
  float here = shallow * (1. - smoothstep(140., 195., q.y));
  c = mix(c, colours[i + 4], here * clamp(shine * .62 * (1. - calm(q) * .5), 0., .5)) + here * wave * vec3(.13, .15, .14);
  return mix(c, vec3(1.), .20 * clamp(1. - q.y / 50., 0., 1.));
}
void main() {
  vec2 q = gl_FragCoord.xy / scale;
  q.y = size.y - q.y;
  float wave = 0.;
  vec2 push = vec2(0);
  for (int i = 0; i < 4; i++) {
    float age = drops[i].z;
    vec2 d = q - drops[i].xy;
    float r = length(d), front = age * mix(95., 46., tiny), w = sin((r - front) * mix(.2, .42, tiny)) * exp(-abs(r - front) / mix(17., 8., tiny)) * exp(-age * mix(1.4, 2.4, tiny));
    push += d / max(r, 1.) * w * 6.;
    wave += w;
  }
  float rough = (noise(q * .05 + flow * .5) - .5) * 13., edge = 1e3;
  for (int i = 0; i < 8; i++) if (wet[i].z > 0.) edge = melt(edge, length(q - wet[i].xy) - wet[i].z, 30.);
  edge += rough * step(edge, 900.);
  float ring = length(q - spread.xy) - spread.z + rough, now = smoothstep(.8, -.8, ring);
  float isWet = smoothstep(.8, -.8, edge), shine = isWet > 0. || shallow > 0. ? light(q + push + vec2(8., 5.) * exp(-abs(edge) / 9.)) : 0.;
  float shade = 1. - .17 * exp(-max(edge, 0.) / 8.);
  vec3 c = mix(glass(q, 0, down.x, shine, wave) * shade, water(q, 0, shine, wave), isWet);
  if (now < 1.) c = mix(mix(glass(q, 6, down.y, shine, wave) * shade, water(q, 6, shine, wave), isWet), c, now);
  c = mix(c, CREAM, .8 * smoothstep(2.6, .6, abs(ring + 1.)) * step(spread.z, 700.));
  c = mix(c, CREAM, .9 * smoothstep(2.9, .7, abs(edge + 1.3)) + .34 * smoothstep(3.6, .4, abs(edge + 13.)) + .16 * smoothstep(4.5, .4, abs(edge + 27.)));
  result = vec4(c + (hash(gl_FragCoord.xy + fract(time) * 91.) - .5) * .02, 1.);
}`
const CORNERS = '#version 300 es\nin vec2 at; void main() { gl_Position = vec4(at, 0, 1); }'
const UNIFORMS = ['size', 'glassSize', 'down', 'time', 'flow', 'scale', 'calmness', 'shallow', 'tiny', 'drops', 'wet', 'colours', 'spread', 'words'] as const

export const clamp = (value: number, low = 0, high = 1) => Math.max(low, Math.min(high, value))
export const mix = (a: number, b: number, t: number) => a + (b - a) * t
export const smooth = (t: number) => { const v = clamp(t); return v * v * (3 - 2 * v) }
/** Always the same "random" number for the same i: each koi's spots, each petal's place. */
const chance = (i: number) => { const v = Math.sin(i * 127.1) * 43758.5453; return v - Math.floor(v) }

// ---------- one koi ----------
const JOINTS = 12
const THICK = [.42, .78, .97, 1, .98, .9, .78, .64, .5, .37, .26, .18]  // from nose to tail
export type Koi = {
  first: boolean; long: number; size: number; x: number; y: number; turn: number; speed: number; beat: number
  /** How much its spots show, and the button it still is (a ball of this radius). */
  painted: number; ball: number
  joints: Spot[]; spots: [along: number, side: number, big: number][]
  body: string; red: string
  /** The small one on the dark island (fish.ts): a little rounder, with an edge and fins in these colours, and nothing under it. */
  edge?: string; fins?: string
}

export function newKoi(): Koi[] {
  return [80, 68, 72, 58, 62].map((long, i) => ({
    first: i === 0, long, size: 1, x: 245, y: 230, turn: 0, speed: 20, beat: i * 3, painted: 1, ball: 0, body: '#fff', red: '#f00',
    joints: Array.from({ length: JOINTS }, (_, j): Spot => [245 - j, 230]),
    spots: Array.from({ length: 4 }, (_, j): [number, number, number] =>
      [.12 + j * .22 + chance(i * 9 + j) * .1, (chance(i * 5 + j) - .5) * .9, .35 + chance(i * 3 + j) * .55]),
  }))
}

/** Puts it somewhere, stretched out behind its nose. */
export function place(koi: Koi, x: number, y: number, turn: number) {
  Object.assign(koi, { x, y, turn })
  koi.joints = koi.joints.map((_, j) => [x - Math.cos(turn) * j * koi.long * koi.size / JOINTS, y - Math.sin(turn) * j * koi.long * koi.size / JOINTS])
}

/** The rest of the body follows the nose. */
export function follow(koi: Koi) {
  const gap = koi.long * koi.size / JOINTS
  koi.joints[0] = [koi.x, koi.y]
  for (let j = 1; j < JOINTS; j++) {
    const [ax, ay] = koi.joints[j - 1], [bx, by] = koi.joints[j], away = Math.hypot(bx - ax, by - ay) || 1
    koi.joints[j] = [ax + (bx - ax) / away * gap, ay + (by - ay) / away * gap]
  }
}

function swimTo(koi: Koi, x: number, y: number, speed: number, dt: number, agile: number) {
  const wanted = Math.atan2(y - koi.y, x - koi.x) - koi.turn
  const turn = Math.atan2(Math.sin(wanted), Math.cos(wanted))
  koi.speed += (Math.min(speed, Math.hypot(x - koi.x, y - koi.y) * 2.2 + 10) - koi.speed) * Math.min(1, dt * 2.6)
  koi.turn += clamp(turn, -1, 1) * dt * (1.5 + koi.speed * .035) * agile
  koi.beat += dt * (3 + koi.speed * .13)
  const sway = koi.turn + Math.sin(koi.beat) * .16
  koi.x += Math.cos(sway) * koi.speed * dt
  koi.y += Math.sin(sway) * koi.speed * dt
}

export function drawKoi(pen: CanvasRenderingContext2D, koi: Koi, softShadow: boolean) {
  const long = koi.long * koi.size, dark = koi.body === DARK, { edge } = koi, round = edge ? 1.15 : 1
  /** A point on the body: joint j, side -1 (left) to 1 (right). */
  const at = (j: number, side: number): Spot => {
    const a = koi.joints[Math.max(0, j - 1)], b = koi.joints[Math.min(JOINTS - 1, j + 1)], away = Math.hypot(a[0] - b[0], a[1] - b[1]) || 1
    const out = THICK[j] * long * .098 * round * side + Math.sin(koi.beat - j * .55) * j * j * .022 * (long / 80)
    return [koi.joints[j][0] - (a[1] - b[1]) / away * out, koi.joints[j][1] + (a[0] - b[0]) / away * out]
  }
  const body = () => {
    const edge = [...Array.from({ length: JOINTS }, (_, j) => at(j, 1)), ...Array.from({ length: JOINTS }, (_, j) => at(JOINTS - 1 - j, -1))]
    const nose: Spot = [koi.joints[0][0] + Math.cos(koi.turn) * long * .05, koi.joints[0][1] + Math.sin(koi.turn) * long * .05]
    pen.beginPath()
    pen.moveTo(...nose)
    for (let j = 0; j < edge.length - 1; j++) pen.quadraticCurveTo(...edge[j], (edge[j][0] + edge[j + 1][0]) / 2, (edge[j][1] + edge[j + 1][1]) / 2)
    pen.quadraticCurveTo(...edge[edge.length - 1], ...nose)
    pen.closePath()
  }
  const tail = () => {
    const end = at(11, 0), before = at(9, 0), reach = long * .27 * round
    const a = Math.atan2(end[1] - before[1], end[0] - before[0]) + Math.sin(koi.beat - 6.4) * .35
    const from = (turn: number, far: number): Spot => [end[0] + Math.cos(turn) * reach * far, end[1] + Math.sin(turn) * reach * far]
    pen.beginPath()
    pen.moveTo(...at(10, 0))
    for (const side of [-1, 1]) {
      pen.quadraticCurveTo(...from(a + side * .75, .5), ...from(a + side * .42, 1))
      pen.quadraticCurveTo(...from(a, .62), ...from(a, .5))
    }
    pen.closePath()
    pen.fill()
    if (edge) pen.stroke()
  }
  const fins = () => {
    for (const [j, big] of [[3, .17], [7, .09]]) for (const side of [-1, 1]) {
      const root = at(j, side * .85), a = koi.turn + Math.PI - side * (.9 + .25 * Math.sin(koi.beat * .7 + j)), reach = long * big * round
      const from = (turn: number, far: number): Spot => [root[0] + Math.cos(turn) * reach * far, root[1] + Math.sin(turn) * reach * far]
      pen.beginPath()
      pen.moveTo(...root)
      pen.quadraticCurveTo(...from(a - side * .55, .9), ...from(a, 1))
      pen.quadraticCurveTo(...from(a + side * .6, .7), ...at(j + 1, side * .8))
      pen.fill()
      if (edge) pen.stroke()
    }
  }
  if (edge) {
    pen.strokeStyle = edge
    pen.lineWidth = 1.1 * koi.size
  } else {
    pen.save()  // its shadow on the ground
    pen.translate(5 * koi.size, 9 * koi.size)
    if (softShadow) pen.filter = `blur(${3 * koi.size}px)`
    pen.fillStyle = softShadow ? 'rgba(140,35,10,.28)' : 'rgba(140,35,10,.16)'
    body()
    pen.fill()
    tail()
    pen.restore()
  }
  pen.fillStyle = koi.fins ?? (dark ? 'rgba(70,28,6,.60)' : 'rgba(255,246,232,.62)')
  fins()
  tail()
  body()
  if (edge) {
    pen.lineWidth = 2.5 * koi.size
    pen.stroke()
  }
  pen.fillStyle = koi.body
  pen.fill()
  pen.save()  // its spots, and the light and shade along it
  pen.clip()
  pen.fillStyle = koi.red
  pen.globalAlpha *= koi.painted
  for (const [along, side, big] of koi.spots) {
    const [x, y] = at(Math.round(along * 11), side * .7)
    pen.beginPath()
    pen.ellipse(x, y, long * .144 * big, long * .102 * big, koi.turn + side, 0, TURN)
    pen.fill()
  }
  if (!edge) {
    pen.strokeStyle = dark ? 'rgba(255,170,80,.22)' : 'rgba(170,50,25,.28)'
    pen.lineWidth = 2.6 * koi.size
    body()
    pen.stroke()
    pen.strokeStyle = dark ? 'rgba(255,220,170,.30)' : 'rgba(255,255,255,.55)'
    pen.lineWidth = 1.3 * koi.size
    pen.beginPath()
    pen.moveTo(...at(2, -.25))
    for (let j = 3; j < 9; j++) pen.lineTo(...at(j, -.25))
    pen.stroke()
  }
  pen.restore()
  if (koi.size > .2) for (const side of [-1, 1]) {
    pen.fillStyle = dark ? '#ffe2b8' : '#3d120e'
    pen.beginPath()
    pen.arc(...at(1, side * .72), long * .013 + .35 * koi.size, 0, TURN)
    pen.fill()
  }
}

// ---------- the pond ----------
/** The koi's way after it left the button, from the island's middle: down, round under the words, back to the right. */
const WAY: Spot[] = [[144, 80], [75, 148], [-45, 150], [-144, 112], [-118, 58], [-20, 60], [58, 106]]
/** And from the small orb, the same way round. */
const ORB_WAY: Spot[] = [[-10, 90], [-75, 148], [-144, 112], [-118, 58], [-20, 60], [58, 106]]

/** The point u (0 to 1) along a smooth line through these spots. */
function along(way: Spot[], u: number): Spot {
  const last = way.length - 1, far = clamp(u) * last, i = Math.min(last - 1, Math.floor(far)), t = far - i
  const [a, b, c, d] = [i - 1, i, i + 1, i + 2].map(j => way[clamp(j, 0, last)])
  const one = (k: 0 | 1) => .5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t * t * t)
  return [one(0), one(1)]
}

export class KoiPond {
  /** Where the pointer moved to in the water, in the island's own pixels: the first koi comes to look. */
  set pointer(spot: Spot | null) {
    this.seen = spot
    this.seenAt = this.now
  }
  private seen: Spot | null = null
  private seenAt = 0

  private room = ISLAND
  /** On a card: the koi keep to this strip along its top, and everything under it is words. */
  private strip: [top: number, low: number] | null = null
  private restAt = Infinity
  /** The typing box: where its words are, from the island's top. The second and third koi swim round them. */
  private row: { top: number; height: number } | null = null
  private shallow = 0                   // how much of the box's water shows
  private round = 0                     // how far the koi have come on their round, each at its own place on it
  private places = [0, 1, 2, 3, 4]
  private phase: PondPhase = 'wait'
  private phaseAt = 0
  private context: WebGL2RenderingContext | null = null
  private gl: WebGL2RenderingContext | null = null   // the same, once it's ready to draw
  private at: Partial<Record<(typeof UNIFORMS)[number], WebGLUniformLocation | null>> = {}
  private pen: CanvasRenderingContext2D | null
  private readonly calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  private koi = newKoi()
  private look: PondLook
  private lookBefore: PondLook
  private spreadFrom: Spot = [0, 0]
  private spreadAt = -1e5
  private state: 'off' | 'box' | 'filling' | 'draining' = 'off'
  private since = 0
  private trail: Place[] = []           // where the koi swam: the water comes up there (reach: when)
  private way: Spot[] = []
  private ball = 0
  private wayBack: Spot[] = []
  private home: () => Spot = () => [0, 24]
  private atHome: (() => void) | null = null
  private hideAt = 0
  private drops: Place[] = []           // reach: when
  private level = 0                     // the microphone, 0 to 1, as it comes in
  private loud = 0                      // and as the water shows it
  private flow = 20 + Math.random() * 9
  private words: [x: number, y: number, halfWide: number, halfTall: number] | null = null
  private quiet: [number, number, number, number] = [155, 60, 90, 16]
  private calmness = 0
  private parts: { element: Element; x: number; y: number }[] = []
  private now = 0
  private last = 0
  private frame = 0
  private slow = 0
  private weak = false

  private water: HTMLCanvasElement
  private fish: HTMLCanvasElement
  private island: HTMLElement

  constructor(water: HTMLCanvasElement, fish: HTMLCanvasElement, island: HTMLElement, look: PondLook) {
    this.water = water
    this.fish = fish
    this.island = island
    this.look = this.lookBefore = look
    this.pen = fish.getContext('2d')
    this.dye()
    window.addEventListener('urpal-voice-level', this.heard)
  }

  /** Gets the graphics card ready ahead of time, so the first click on the mic doesn't wait for it. */
  warm() {
    if (this.context || this.calm) return
    const gl = this.context = this.water.getContext('webgl2', { antialias: false, alpha: false, powerPreference: 'low-power', failIfMajorPerformanceCaveat: true })
    this.water.dataset.ready = 'false'  // black until its first picture
    if (!gl) return  // no graphics card to speak of: the koi swim on the island's own colour
    // The graphics card can start over (sleep, a new driver): no water until it's back.
    this.water.addEventListener('webglcontextlost', event => { event.preventDefault(); this.gl = null; this.water.dataset.ready = 'false' })
    this.water.addEventListener('webglcontextrestored', () => this.prepare(gl))
    this.prepare(gl)
  }

  private prepare(gl: WebGL2RenderingContext) {
    const program = gl.createProgram()
    for (const [kind, source] of [[gl.VERTEX_SHADER, CORNERS], [gl.FRAGMENT_SHADER, SHADER]] as const) {
      const shader = gl.createShader(kind)!
      gl.shaderSource(shader, source)
      gl.compileShader(shader)
      gl.attachShader(program, shader)
    }
    gl.bindAttribLocation(program, 0, 'at')
    gl.linkProgram(program)
    // Asking whether it worked waits for it: asked a little later, it's long done.
    const ready = () => {
      if (gl.isContextLost()) return
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return console.warn('The pond has no water:', gl.getProgramInfoLog(program))
      gl.useProgram(program)
      for (const name of UNIFORMS) this.at[name] = gl.getUniformLocation(program, name)
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
      gl.enableVertexAttribArray(0)
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
      this.gl = gl
      this.water.dataset.ready = 'true'
      if (this.state === 'off') this.draw()  // the very first picture is the slow one: drawn while nobody sees it
    }
    window.setTimeout(ready, 250)
  }

  destroy() {
    window.removeEventListener('urpal-voice-level', this.heard)
    window.cancelAnimationFrame(this.frame)
    this.gl = null
  }

  /** The mic was pressed, or a request sent. from: that button's middle and radius, from the island's middle and top; null: the
   *  small orb itself. swims: false when the pond was there all along and is only seen again. */
  open(from: { x: number; y: number; ball: number } | null, swims: boolean) {
    this.atHome = null
    const stay = this.state === 'box' && this.row && swims && !this.calm  // the box's koi are in the water already: they only grow
    this.restAt = Infinity
    this.begin('filling')
    const start: Spot = from ? [from.x, from.y] : [0, 24]
    this.ball = from?.ball ?? 0
    this.way = [start, ...(from ? WAY : ORB_WAY)].map(([x, y]): Spot => [this.middle + x, y])
    this.trail = []
    this.drops = []
    this.loud = 0
    this.pointer = null
    if (swims && !this.calm) this.takePlaces(!!stay)
    else this.koi.forEach((koi, i) => { this.settle(koi, i); koi.speed = 24 })
    if (swims && !this.calm) {
      Object.assign(this.koi[0], { size: .12, painted: 0, ball: this.ball })
      place(this.koi[0], ...this.way[0], 1.4)
    } else this.since = this.now - FULL_MS - 1
    this.step(0)
  }

  /** The first koi goes on from the end of its way out of the button. Each of the others takes the free place nearest to it (stay: two
   *  were in the typing box already) or comes in from outside, right next to its own place: so they don't meet in one pile. */
  private takePlaces(stay: boolean) {
    const [x] = this.way[this.way.length - 1], free = this.koi.slice(1).map((_, i) => i + 1)
    this.round = Math.acos(clamp((this.middle - x) / (.62 * this.room.width), -1, 1)) - .22 * Math.sin(this.now / 4100)
    this.places[0] = 0
    for (const i of stay ? [1, 2, 3, 4] : free.slice()) {
      const koi = this.koi[i], here = stay && this.small(i)
      const spots = free.map((spot): [number, Spot] => { this.places[i] = spot; return [spot, this.onRound(i, .2)] })
      if (here) spots.sort(([, a], [, b]) => Math.hypot(a[0] - koi.x, a[1] - koi.y) - Math.hypot(b[0] - koi.x, b[1] - koi.y))
      const [spot, [px, py]] = spots[0]
      this.places[i] = spot
      free.splice(free.indexOf(spot), 1)
      if (here) continue
      Object.assign(koi, { size: 1, painted: 1, ball: 0, speed: 150 })
      if (px < this.room.left || px > this.room.left + this.room.width) this.settle(koi, i)
      else place(koi, px + 45, this.room.height + 80, Math.atan2(py - this.room.height - 80, -45))
    }
  }

  /** The open typing box: shallow water, and two small koi round its words (row; null: water only). Called again when it changes. */
  box(row: { top: number; height: number } | null) {
    const fits = row && row.top + row.height < 190 ? row : null, came = fits && !this.row
    this.row = fits
    this.hideAt = 0
    if (this.state === 'off') {
      this.warm()
      this.state = 'box'
      this.since = this.now
    }
    if (this.state !== 'box') return  // after the pond has drained
    this.show(true)
    this.drops = []
    if (came) this.koi.forEach((koi, i) => { if (this.small(i)) this.settle(koi, i) })
    this.wake()
    this.step(0)
  }

  /** A letter was typed here, from the island's middle and top. */
  letter(x: number, y: number) {
    if (this.state !== 'box' || this.calm) return
    if (!this.drops.length || this.now - this.drops[0][2] > LETTER_MS) this.drops = [[this.middle + x, y, this.now] as Place, ...this.drops].slice(0, 4)
    this.wake()
  }

  /** The water of a card (pond-card.tsx): there at once, over all of it, for as long as the card is. Called again when its size changes. */
  card(width: number, height: number, strip: [top: number, low: number]) {
    this.room = { wide: width, tall: height, left: 0, width, height }
    this.strip = strip
    this.quiet = [width / 2, (strip[1] + 26 + height) / 2, width / 2, (height - strip[1] - 26) / 2]
    this.calmness = 1
    if (this.state === 'off') {
      this.koi = this.koi.slice(0, 4)
      this.begin('filling')
      this.since = this.now - FULL_MS - 1
      this.koi.forEach((koi, i) => this.settle(koi, i))
    }
    this.wake()
    this.step(0)
  }

  /** A card's or the box's koi swim on for a while. */
  wake = () => {
    if (!this.strip && this.state !== 'box') return
    this.restAt = this.now + REST_MS
    this.step(.01)
  }

  /** The koi swims back to the button (home: its middle, from the island's middle and top) and the water goes with it. */
  close(home: () => Spot, atHome: () => void) {
    if (this.state !== 'filling' || this.calm) { this.hide(); atHome(); return }
    this.begin('draining')
    this.home = home
    this.atHome = atHome
    this.pointer = null
    const [first] = this.koi
    this.ball = 19.5
    this.wayBack = [[first.x, first.y], [first.x + Math.cos(first.turn) * 80, first.y + Math.sin(first.turn) * 60]]
    this.step(0)
  }

  /** The island shrinks back to the small orb: the water fades with it. */
  hide() {
    this.row = null
    if (this.state === 'off') return
    this.show(false)
    this.atHome?.()
    this.atHome = null
    this.restAt = Infinity
    if (this.calm) this.state = 'off'
    else {
      this.hideAt = this.now + 450
      this.step(.01)
    }
  }

  /** Another look. from: where it was picked, from the island's middle and top; its colours spread from there like water. null: at once. */
  paint(look: PondLook, from: Spot | null) {
    if (look === this.look) return
    this.lookBefore = this.look
    this.look = look
    this.dye()
    if (!from || !this.gl || this.calm) {
      if (this.state !== 'off') this.step(0)
      return
    }
    this.spreadFrom = [this.middle + from[0], from[1]]
    this.spreadAt = this.now
    if (this.state === 'off') this.show(true)
    this.step(0)
  }

  setPhase(phase: PondPhase) {
    if (phase !== this.phase) this.phaseAt = this.now
    this.phase = phase
  }

  /** A word (or a step) comes up here, in the island's own pixels: rings run out from it, and some koi come to look. */
  drop(x: number, y: number) {
    this.drops = [[this.room.left + x, y, this.now] as Place, ...this.drops].slice(0, 4)
  }

  /** Where the words are, in the island's own pixels: the water is calm there and the koi keep off. */
  keepClear(box: { left: number; top: number; width: number; height: number } | null) {
    this.words = box && [this.room.left + box.left + box.width / 2, box.top + box.height / 2, box.width / 2, box.height / 2]
  }

  private heard = (event: Event) => { this.level = clamp(Number((event as CustomEvent).detail) / LOUDEST || 0) }

  private dye() {
    this.koi.forEach((koi, i) => { [koi.body, koi.red] = LOOKS[this.look].koi[i] })
  }

  private get middle() { return this.room.wide / 2 }

  /** Where koi i is on the round they all swim: to the right above, back to the left below, turning outside the pond. Each has
   *  its own place on it, so they never swim in one pile. ahead: a little further on. x: above, they keep under the words. */
  private onRound(i: number, ahead: number, x?: number): Spot {
    if (this.row && (this.state === 'box' || this.state === 'draining')) {  // over the typing box's words, and back under them
      const wide = this.island.clientWidth, a = this.round + i * Math.PI + .2 * Math.sin(this.now / 3300 + i * 2) + ahead
      return [this.middle - wide * .6 * Math.cos(a), this.row.top + this.row.height / 2 - (this.row.height / 2 - 7) * clamp(Math.sin(a) * 2.4, -1, 1)]  // across only outside the box, never through the words
    }
    const { left, width, height } = this.room, [cx, cy, halfWide, halfTall] = this.quiet
    const a = this.round + this.places[i] * TURN / this.koi.length + .22 * Math.sin(this.now / 4100 + i * 2) + ahead
    const at = left + width * (.5 - (this.strip ? .74 : .62) * Math.cos(a)), beside = smooth(((x ?? at) - cx - halfWide - 20) / 50)
    const low = this.strip ? this.strip[1] : height * .9
    const top = this.strip ? this.strip[0] : Math.min(low - 26, mix(Math.max(height * .5, cy + halfTall + 24), height * .42, beside))
    return [at, (top + low) / 2 - (low - top) / 2 * clamp(Math.sin(a) * 1.5, -1, 1)]
  }

  /** One of the typing box's two. */
  private small(i: number) { return i === 1 || i === 2 }

  private settle(koi: Koi, i: number) {
    koi.size = this.strip ? .86 : this.state === 'box' ? SMALL : 1
    koi.painted = 1
    const [x, y] = this.onRound(i, 0), next = this.onRound(i, .05)
    place(koi, x, y, Math.atan2(next[1] - y, next[0] - x))
  }

  private begin(state: 'filling' | 'draining') {
    this.warm()
    this.state = state
    this.since = this.now
    this.hideAt = 0
    this.show(true)
    // The typing box's parts: each goes as the water reaches it, and comes back as it leaves.
    const box = this.island.getBoundingClientRect()
    this.parts = Array.from(this.island.querySelectorAll('[data-dry]')).map(element => {
      const own = element.getBoundingClientRect()
      return { element, x: own.left - box.left + own.width / 2, y: own.top - box.top + Math.min(24, own.height / 2) }
    })
  }

  private show(on: boolean) {
    for (const canvas of [this.water, this.fish]) canvas.dataset.on = String(on)
    if (on) this.fish.dataset.under = String(this.state === 'box')  // the box's koi swim under its words and buttons
  }

  /** The next picture is drawn, after this one or now. */
  private step(dt: number) {
    if (dt === 0) this.draw()
    if (!this.frame && !this.calm) {
      this.last = performance.now()
      this.frame = window.requestAnimationFrame(this.tick)
    }
  }

  private tick = (at: number) => {
    this.frame = window.requestAnimationFrame(this.tick)
    const took = at - this.last
    if (took < FRAME_MS) return
    this.last = at
    // A slow PC: fewer dots and plainer shadows, instead of a jerky pond.
    if (!this.weak && this.now - this.since > 300) {
      this.slow = took > WEAK_MS && took < 500 ? this.slow + 1 : Math.max(0, this.slow - 1)
      if (this.slow > 40) this.weak = true
    }
    const dt = Math.min(.05, Math.max(0, took / 1000))
    this.now += dt * 1000
    if (this.now > this.restAt) {
      window.cancelAnimationFrame(this.frame)
      this.frame = 0
      return
    }
    const age = this.now - this.since, spreading = this.now - this.spreadAt < SPREAD_MS
    if (this.state === 'draining' && age > KOI_HOME_MS) {
      this.atHome?.()
      this.atHome = null
    }
    if (this.state === 'off' ? !spreading : this.state === 'draining' ? age > KOI_HOME_MS + 60 && !spreading : this.hideAt > 0 && this.now > this.hideAt) {
      this.parts.forEach(({ element }) => element.removeAttribute('data-gone'))
      if (this.state === 'draining' && this.row) {  // the typing box again
        this.state = 'box'
        this.drops = []
        this.show(true)
        this.wake()
        return
      }
      window.cancelAnimationFrame(this.frame)
      this.frame = 0
      this.state = 'off'
      this.shallow = 0
      this.show(false)
      return
    }
    if (this.state !== 'off') this.move(dt)
    this.draw()
  }

  /** The places the water has reached. */
  private wet(): Place[] {
    const age = this.now - this.since, [first] = this.koi
    if (this.state === 'off' || this.state === 'box') return []
    if (this.state === 'filling') {
      if (age > FULL_MS || this.calm) return [[this.middle, 100, 2000]]
      const last = this.trail[this.trail.length - 1]
      if (!last || (this.trail.length < 8 && this.now - last[2] > 135)) this.trail.push([first.x, first.y, this.now])
      return this.trail.map(([x, y, then]) => [x, y, 190 * (1 - Math.exp(-(this.now - then) / 400)) + Math.max(0, age - 1200) * .5 + 1])
    }
    const u = age / KOI_HOME_MS, reach = u < .8 ? mix(430, 34, Math.pow(smooth(u / .8), .8)) : 34 * (1 - (u - .8) / .2)
    return u < 1 && reach > 1 ? [[first.x, first.y, reach]] : []
  }

  private move(dt: number) {
    const age = this.now - this.since, [drop] = this.drops, fresh = drop && this.now - drop[2] < 1100
    const { phase, row } = this, boxed = this.state === 'box' || (this.state === 'draining' && !!row)
    const words: typeof this.words = boxed ? row && [this.middle, row.top + row.height / 2, this.island.clientWidth / 2 - 62, row.height / 2 - 14] : this.words
    this.shallow += ((this.row || this.state === 'box' ? 1 : 0) - this.shallow) * (1 - Math.exp(-dt * 6))
    const wanted = phase === 'work' ? .24 + .07 * Math.sin(this.now / 430) : phase === 'done' ? .9 * Math.exp((this.phaseAt - this.now) / 520) + .06 : .05 + this.level * .9
    this.loud += (wanted - this.loud) * (1 - Math.exp(-dt * (wanted > this.loud ? 17 : 3.6)))
    this.flow += dt * (.55 + this.loud * 2.2)
    const ease = 1 - Math.exp(-dt * 7)
    if (words) words.forEach((value, i) => { this.quiet[i] += (value - this.quiet[i]) * ease })
    if (!this.strip) this.calmness += ((words ? (phase === 'wait' ? .7 : 1) : 0) - this.calmness) * ease
    this.round += dt * (boxed ? .24 : phase === 'work' ? .42 : this.strip ? .2 : .15 + this.loud * .12)

    for (const [i, koi] of this.koi.entries()) {
      if (this.state === 'box' && !(row && this.small(i))) continue
      if (koi.first && this.state === 'filling' && age < SWIM_MS) {  // out of the button
        const u = age / SWIM_MS, eased = 1 - Math.pow(1 - u, 1.65), grown = smooth((age - 30) / 330)
        const [x, y] = along(this.way, eased), next = along(this.way, eased + .012)
        if (Math.hypot(next[0] - x, next[1] - y) > .01) koi.turn = Math.atan2(next[1] - y, next[0] - x)
        Object.assign(koi, { x, y, size: mix(.12, 1, grown), painted: smooth((age - 200) / 400), ball: this.ball * (1 - grown), speed: 90 })
        koi.beat += dt * (9 + 18 * (1 - u))
        follow(koi)
        continue
      }
      if (koi.first && this.state === 'draining') {  // and back into it
        const u = clamp(age / KOI_HOME_MS), [hx, hy] = this.home(), end: Spot = [this.middle + hx, hy]
        const [a, b] = this.wayBack, c: Spot = [end[0] - 120, end[1] - 2]
        const on = (z: number): Spot => {
          const n = 1 - z
          return [0, 1].map(k => n * n * n * a[k] + 3 * n * n * z * b[k] + 3 * n * z * z * c[k] + z * z * z * end[k]) as Spot
        }
        const [x, y] = on(smooth(u)), next = on(Math.min(1, smooth(u) + .01)), folded = smooth((u - .70) / .30)
        if (Math.hypot(next[0] - x, next[1] - y) > .02) koi.turn = Math.atan2(next[1] - y, next[0] - x)
        Object.assign(koi, { x, y, size: mix(1, .12, folded), painted: 1 - folded, ball: this.ball * folded })
        koi.beat += dt * 20
        follow(koi)
        continue
      }
      koi.ball = 0
      koi.painted = 1
      const small = boxed && this.small(i)
      koi.size += ((this.strip ? .86 : small ? SMALL : 1) - koi.size) * (1 - Math.exp(-dt * 5))
      let [x, y] = this.onRound(i, .3, koi.x)
      const curious = !boxed && koi.first && ((this.now - this.seenAt < LOOK_MS ? this.seen : null) ?? (phase === 'talk' && fresh ? [drop[0] - this.room.left, drop[1] + 50] : null))
      if (curious) {  // only one of them comes to look, and swims round it: on the spot it would curl up
        const cx = this.room.left + curious[0], round = Math.atan2(koi.y - curious[1], koi.x - cx) + .9
        ;[x, y] = [cx + 40 * Math.cos(round), curious[1] + 40 * Math.sin(round)]
      }
      // They keep some distance, so each one can be seen.
      let sx = 0, sy = 0
      if (!boxed) for (const other of this.koi) if (other !== koi) for (const [mine, its] of [[1, 1], [1, 6], [6, 6], [1, 10]]) {
        const dx = koi.joints[mine][0] - other.joints[its][0], dy = koi.joints[mine][1] - other.joints[its][1], away = Math.hypot(dx, dy) || 1
        if (away < 40) { sx += dx / away * (40 - away); sy += dy / away * (40 - away) }
      }
      koi.x += clamp(sx, -30, 30) * dt * .8
      koi.y += clamp(sy, -30, 30) * dt * .8
      // Behind its place on the round it swims faster, ahead of it slower.
      const far = Math.hypot(x - koi.x, y - koi.y), pace = curious ? 56 : small ? 34 * clamp(far / 55, .4, 3) : (phase === 'work' ? 78 : this.strip ? 34 : 30) * clamp(far / 75, .5, 2.6)
      swimTo(koi, x + sx, y + sy, (this.state === 'filling' && age < 1000 ? 150 : pace) + this.loud * 14, dt, age < 1000 ? 1.5 : 1)
      const [cx, cy, halfWide, halfTall] = this.quiet, under = Math.min(cy + halfTall + 22, this.room.height * .88)
      if (!this.strip && !boxed && koi.y < under && koi.x < cx + halfWide + 30 && koi.x > this.room.left) koi.y += Math.min(under - koi.y, 30) * dt * 4.5  // off the words
      follow(koi)
    }
  }

  private draw() {
    const scale = this.weak ? 1 : Math.min(2, window.devicePixelRatio || 1), wide = Math.round(this.room.wide * scale), tall = Math.round(this.room.tall * scale)
    for (const canvas of [this.water, this.fish]) if (canvas.width !== wide || canvas.height !== tall) { canvas.width = wide; canvas.height = tall }
    const wet = this.wet()
    if (this.parts.length && this.now - this.since < 2600) {
      const left = this.middle - this.island.clientWidth / 2
      for (const { element, x, y } of this.parts) element.toggleAttribute('data-gone', wet.some(([cx, cy, reach]) => Math.hypot(left + x - cx, y - cy) < reach))
    }
    this.drawWater(wet, scale)
    this.drawFish(wet, scale)
  }

  private drawWater(wet: Place[], scale: number) {
    const { gl, at } = this
    if (!gl) return
    const now = LOOKS[this.look], before = LOOKS[this.lookBefore], u = (this.now - this.spreadAt) / SPREAD_MS
    const drops = new Float32Array(12), places = new Float32Array(24)
    for (let i = 0; i < 4; i++) {
      const drop = this.drops[i]
      drops.set(drop ? [drop[0], drop[1], clamp((this.now - drop[2]) / 1000, 0, 30)] : [0, 0, 30], i * 3)
    }
    wet.slice(0, 8).forEach((one, i) => places.set(one, i * 3))
    gl.viewport(0, 0, this.water.width, this.water.height)
    gl.uniform2f(at.size!, this.room.wide, this.room.tall)
    gl.uniform2f(at.glassSize!, this.island.clientWidth || 1, this.island.clientHeight || 1)
    gl.uniform2f(at.down!, now.down, before.down)
    gl.uniform1f(at.time!, this.now / 1000 % 100)
    gl.uniform1f(at.flow!, this.flow)
    gl.uniform1f(at.scale!, scale)
    gl.uniform1f(at.calmness!, this.calmness)
    gl.uniform1f(at.shallow!, this.calm && this.state === 'box' ? 1 : this.shallow)
    gl.uniform1f(at.tiny!, this.state === 'box' ? 1 : 0)
    gl.uniform3fv(at.drops!, drops)
    gl.uniform3fv(at.wet!, places)
    gl.uniform3fv(at.colours!, [...now.colours.flat(), ...before.colours.flat()])
    gl.uniform3f(at.spread!, this.spreadFrom[0], this.spreadFrom[1], u >= 1 ? 2000 : 470 * (1 - Math.pow(1 - u, 1.45)))
    gl.uniform4f(at.words!, ...this.quiet)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }

  private drawFish(wet: Place[], scale: number) {
    const { pen } = this
    if (!pen) return
    pen.setTransform(1, 0, 0, 1, 0, 0)
    pen.clearRect(0, 0, this.fish.width, this.fish.height)
    const small = this.row && this.state !== 'off' ? this.koi.filter((_, i) => this.small(i)) : []
    if (!wet.length && !small.length) return
    pen.setTransform(scale, 0, 0, scale, 0, 0)
    const full = wet.some(([, , reach]) => reach > 600), [first] = this.koi, soft = !this.weak
    if (this.state === 'box') {
      const { top, height } = this.row!
      for (const koi of small) {  // on its way to the other side of the words (the box grew): fainter, so they stay easy to read
        pen.globalAlpha = .3 + .7 * clamp((Math.abs(koi.y - top - height / 2) - height / 2 + 18) / 6)
        drawKoi(pen, koi, soft)
      }
      pen.globalAlpha = 1
      return
    }
    pen.save()
    if (!full) {  // only where there's water
      pen.beginPath()
      for (const [x, y, reach] of wet) { pen.moveTo(x + reach, y); pen.arc(x, y, Math.max(0, reach - 3), 0, TURN) }
      pen.clip()
    }
    for (const koi of this.koi) if (full || !(koi.first || small.includes(koi))) drawKoi(pen, koi, soft)
    this.drawPetals(pen)
    pen.lineWidth = 1.3
    for (const [x, y, then] of this.drops) for (const later of [0, .16]) {
      const age = (this.now - then) / 1000, reach = (age - later) * 62
      if (reach <= 0 || age >= 1.7) continue
      pen.strokeStyle = `rgba(255,250,240,${.6 * Math.pow(1 - age / 1.7, 1.6)})`
      pen.beginPath()
      pen.ellipse(x, y + 4, reach * 1.15, reach * .62, 0, 0, TURN)
      pen.stroke()
    }
    pen.restore()
    if (full) return
    for (const koi of small) drawKoi(pen, koi, soft)
    if (first.size > .16) drawKoi(pen, first, soft)  // over the water's edge, not cut off by it
    if (first.ball > 4) {
      pen.fillStyle = first.body
      pen.beginPath()
      pen.arc(first.x, first.y, first.ball, 0, TURN)
      pen.fill()
    }
  }

  /** Petals drift by, but not over the words or the buttons. */
  private drawPetals(pen: CanvasRenderingContext2D) {
    const t = this.now / 1000, [cx, cy, halfWide, halfTall] = this.quiet, { left, width, height } = this.room
    for (let i = 0; i < 7; i++) {
      const x = (chance(i + 3) * width + t * (3 + i) + Math.sin(t * .4 + i) * 10) % (width + 30) - 15 + left
      const y = (this.strip ? this.strip[1] + 18 : height) * (.1 + .86 * chance(i + 20)) + Math.sin(t * .5 + i * 2) * 5
      const free = Math.min(Math.max(Math.abs(x - cx) - halfWide, Math.abs(y - cy) - halfTall), Math.max(left + width - 45 - x, y - 44), Math.max(x - left - 46, y - 44))
      pen.save()
      pen.globalAlpha = clamp((free - 7) / 12)
      pen.translate(x, y)
      pen.rotate(t * .2 + i)
      pen.fillStyle = 'rgba(150,40,15,.18)'
      pen.beginPath()
      pen.ellipse(2, 4, 4.6, 2.7, 0, 0, TURN)
      pen.fill()
      pen.fillStyle = LOOKS[this.look].petals[i % 2]
      pen.beginPath()
      pen.moveTo(-5, 0)
      pen.quadraticCurveTo(0, -5, 5, -.6)
      pen.quadraticCurveTo(3.4, .2, 5, 1)
      pen.quadraticCurveTo(0, 4.6, -5, 0)
      pen.fill()
      pen.restore()
    }
  }
}
