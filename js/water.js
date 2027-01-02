'use strict';
/* The water. What lies in it is painted first (the sun, the words, the koi), then the surface bends it all: every drop, every koi and your pointer leave rings.
   Without WebGL there's no Water, and the page keeps its plain words and the still sun. */
{
  const UP = window.UP, { clamp, mix } = UP;
  const TURN = Math.PI * 2;

  const TOP = 'precision highp float;\nvarying vec2 vAt;\nuniform vec2 uSize;\nuniform float uTime, uNight;\n';
  const NOISE = `
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
float cloud(vec2 p) { return noise(p) * .6 + noise(p * 2.1 + 7.3) * .28 + noise(p * 4.3 + 1.9) * .12; }
`;
  const PLACE = 'attribute vec2 aAt;\nvarying vec2 vAt;\nuniform vec2 uSize;\nvoid main() { vAt = aAt; vec2 at = aAt / uSize * 2. - 1.; gl_Position = vec4(at.x, -at.y, 0, 1); }';

  /* the ground of the pond, and Pal: the sun in the water, looking at you */
  const BED = TOP + NOISE + `
uniform vec3 uSun, uFrom, uTo;
uniform vec2 uLook;
uniform float uShut, uUp, uWarm, uPlum;
void main() {
  vec2 p = vAt, q = p / uSize.y;
  float far = length((p - uSun.xy) / uSun.z), ground = cloud(q * 3.1 + 4.);
  vec3 deep = mix(vec3(.022, .098, .112), vec3(.094, .040, .072), smoothstep(-.05, 1.1, q.y * .8 + (p.x / uSize.x - .4) * .55) * uPlum);
  deep *= .78 + .95 * ground;
  float stones = smoothstep(.55, .9, noise(q * 11. + 3.)) * smoothstep(.35, .8, ground);
  deep += vec3(.022, .034, .034) * stones;
  vec3 warm = mix(uFrom, uTo, .45);
  deep += warm * (.34 * exp(-far * .95) + .075 * exp(-far * .32)) * uWarm * uUp;
  // the disc: whole at the top, broken by the waves further down
  vec2 s = (p - uSun.xy) / uSun.z;
  float low = smoothstep(.05, 1.25, s.y);
  s.x += (sin(s.y * 17. - uTime * 1.7) * .020 + sin(s.y * 31. + uTime * 2.3) * .012) * (.06 + 2.8 * low);
  float disc = smoothstep(1., 1. - 2.4 / uSun.z, length(s));
  float cut = noise(vec2(s.x * 1.25 + 9., s.y * 15. - uTime * .6));
  disc *= 1. - smoothstep(.52, .62, cut + low * .34 - .18) * smoothstep(.46, .78, s.y);
  float drift = abs(s.x) - .62 * (1. - smoothstep(.8, 1.75, s.y)) - .05;  // and the light it leaves below itself
  float trail = smoothstep(.04, -.04, drift) * step(.9, s.y) * smoothstep(1.8, .95, s.y) * smoothstep(.56, .66, noise(vec2(s.x * 1.4 + 4., s.y * 14. - uTime * .6)));
  vec3 skin = mix(uFrom, uTo, clamp(s.x * .42 + .5 + s.y * .12, 0., 1.)) * (1.02 - .2 * smoothstep(-.9, 1., s.y));
  vec3 col = mix(deep, skin, max(disc, trail * .7) * uUp * mix(1., .34, uNight));
  // two eyes
  vec2 e = s - uLook; e.x = abs(e.x) - .205;
  float tall = mix(.175, .022, uShut);
  float bend = min(.1, tall); vec2 inside = abs(e) - vec2(.1, tall) + bend;
  float eye = length(max(inside, 0.)) + min(max(inside.x, inside.y), 0.) - bend;
  col = mix(col, vec3(1., .965, .93), smoothstep(1.5 / uSun.z, -1.5 / uSun.z, eye) * uUp * mix(1., .5, uNight));
  col = mix(col, col * vec3(.42, .52, .74), uNight);
  gl_FragColor = vec4(col, 1);
}`;

  /* the words, lying in the water */
  const WORDS = TOP + `
uniform sampler2D uWords;
uniform vec4 uBox;
uniform vec3 uInk;
uniform float uSeen, uLoose, uDrop;
void main() {
  vec2 p = vAt - vec2(0., uDrop);
  p += uLoose * vec2(sin(p.y * .052 + uTime * 5.) * 9. + sin(p.y * .13 - uTime * 7.) * 4., sin(p.x * .021 + uTime * 4.) * 12.);
  vec2 at = (p - uBox.xy) / uBox.zw;
  if (at.x < 0. || at.y < 0. || at.x > 1. || at.y > 1.) discard;
  gl_FragColor = vec4(uInk, texture2D(uWords, at).a * uSeen);
}`;

  /* one koi: a ribbon along its spine, and fans for the fins and the tail */
  const KOI_AT = `
attribute vec2 aAt, aIn, aSide;
attribute vec2 aHow;
varying vec2 vAt, vIn, vSide, vHow;
uniform vec2 uSize, uShift;
void main() { vAt = aAt; vIn = aIn; vSide = aSide; vHow = aHow; vec2 at = (aAt + uShift) / uSize * 2. - 1.; gl_Position = vec4(at.x, -at.y, 0, 1); }`;
  const KOI = TOP + NOISE + `
varying vec2 vIn, vSide, vHow;
uniform vec3 uBody, uRed, uDark, uWater, uSun, uFrom;
uniform float uLong, uSeed, uPixel, uShade, uDeep, uInkier;
void main() {
  float fin = vHow.y, edge, alpha; vec3 col;
  vec2 m = vec2(vIn.x, vIn.y * vHow.x / uLong);
  float patches = cloud(vec2(m.x * 4.6, m.y * 9.) + uSeed), marks = noise(vec2(m.x * 9., m.y * 15.) + uSeed * 1.7);
  if (fin < .5) {
    edge = (1. - abs(vIn.y)) * vHow.x;
    alpha = smoothstep(-.4 * uPixel, 1.1 * uPixel, edge);
    if (uShade > .5) alpha = smoothstep(-.34, .55, 1. - abs(vIn.y));
    float v = clamp(vIn.y, -1., 1.), up = sqrt(max(0., 1. - v * v));
    col = uBody;
    float head = smoothstep(.10, .2, m.x);
    col = mix(col, uRed, smoothstep(.485, .53, patches + .05 * (1. - abs(v))));
    col = mix(col, uDark, smoothstep(.60, .64, marks + uInkier) * step(.001, uInkier + .2));
    // scales
    float size = uLong * .021;
    vec2 g = vec2(m.x * uLong, asin(v) * vHow.x) / size; g.x += mod(floor(g.y + .5), 2.) * .5;
    vec2 cell = vec2(fract(g.x) - .5, fract(g.y + .5) - .5);
    col *= 1. - .17 * head * smoothstep(.30, .62, length(cell + vec2(.16, 0.))) * smoothstep(1., .6, abs(v)) * smoothstep(.98, .8, m.x);
    // the head: a cheek line and the eyes
    col *= 1. - .16 * smoothstep(.016, .0, abs(m.x - .185 + v * v * .05)) * step(.1, abs(v));
    vec2 eye = vec2((m.x - .066) * uLong, (abs(v) - .80) * vHow.x);
    col = mix(col, vec3(.07, .03, .03), smoothstep(uLong * .0155, uLong * .0155 - 1.4 * uPixel, length(eye)));
    // the fin on its back
    float back = smoothstep(.30, .38, m.x) * smoothstep(.70, .60, m.x);
    col = mix(col, mix(col, vec3(1.), .25) , back * smoothstep(.16, .04, abs(v + .02 * sin(m.x * 60.))));
    col *= 1. - .22 * back * smoothstep(.10, .0, abs(abs(v) - .17));
    // round, wet, and lit by the low sun
    vec3 n = vec3(vSide * v, up);
    vec2 to = uSun.xy - vAt; float near = exp(-length(to) / uSun.z * .55);
    col *= .46 + .60 * up;
    col += uFrom * uBody * near * .55 * max(0., dot(n.xy, normalize(to))) ;
    float wet = pow(max(0., dot(n, normalize(vec3(-.34, -.62, .74)))), 26.);
    col += vec3(.95, .97, 1.) * wet * .34;
  } else {
    float r = vIn.y, a = vIn.x;  // out from the root, and across
    float side = min(a, 1. - a);
    edge = min((1. - r), side * r * 3.);
    alpha = smoothstep(0., .09, edge) * mix(.94, .30, r * r);
    float rays = .5 + .5 * sin(a * vHow.x);
    alpha *= .84 + .16 * rays;
    col = mix(uBody, uRed, fin > 1.5 ? smoothstep(.75, .1, r) * .75 : smoothstep(.5, 0., r) * .5) * (.66 + .18 * rays);
    if (uShade > .5) alpha *= .6;
  }
  col = mix(col, uWater, uDeep);
  col = mix(col, col * vec3(.44, .54, .78), uNight);
  if (uShade > .5) gl_FragColor = vec4(uWater * .25, alpha * uShade * .5 * (1. - uDeep));
  else gl_FragColor = vec4(col, alpha * (1. - uDeep * .25));
}`;

  /* lily pads, on top */
  const PAD = TOP + NOISE + `
uniform vec4 uPad;
uniform vec3 uSun, uFrom;
uniform float uShade, uPixel, uKind, uFlat;
void main() {
  vec2 d = vAt - uPad.xy;
  if (uKind > .5) {  // a cherry petal
    vec2 t = vec2(cos(uPad.w) * d.x + sin(uPad.w) * d.y, (cos(uPad.w) * d.y - sin(uPad.w) * d.x) / uFlat) / uPad.z;
    float u = t.x * .5 + .5, width = .74 * pow(max(u, 0.), .62) * pow(max(1. - u, 0.), .30), inside = width - abs(t.y) - .26 * smoothstep(.84, 1., u) * smoothstep(.22, 0., abs(t.y));
    float there = smoothstep(0., 1.8 * uPixel / uPad.z, inside);
    if (uShade > .5) { gl_FragColor = vec4(0., .012, .016, there * .38); return; }
    vec3 pink = mix(vec3(.80, .42, .45), vec3(.93, .74, .71), smoothstep(.0, .75, u)) * (.84 + .16 * smoothstep(.0, .35, abs(t.y)));
    gl_FragColor = vec4(mix(pink, pink * vec3(.42, .50, .72), uNight), there * .94);
    return;
  }
  float r = length(d) / uPad.z, a = atan(d.y, d.x) - uPad.w;
  a = mod(a + 3.14159, 6.28318) - 3.14159;
  float rim = 1. + .018 * sin(a * 5. + uPad.w * 3.) + .010 * sin(a * 11.);
  float notch = smoothstep(.0, .035, abs(a) - .17 * (1.15 - .4 * r));
  float alpha = smoothstep(rim, rim - 1.6 * uPixel / uPad.z, r) * notch;
  if (uShade > .5) { gl_FragColor = vec4(0., .012, .016, smoothstep(1.12, .7, r) * .5); return; }
  float veins = smoothstep(.10, .0, abs(fract(a * 13. / 6.28318 + .5) - .5) * r * 1.0) * smoothstep(.96, .5, r);
  vec3 col = mix(vec3(.055, .155, .125), vec3(.105, .245, .180), smoothstep(.1, 1., r) * .7 + .4 * cloud(d * .03 + uPad.w));
  col *= 1. - .22 * veins;
  col += vec3(.16, .22, .15) * smoothstep(.93, .985, r) * .5;
  vec2 to = uSun.xy - uPad.xy;
  col += uFrom * .34 * exp(-length(uSun.xy - vAt) / uSun.z * .5) * smoothstep(.5, 1., r) * max(0., dot(normalize(d), normalize(to)));
  col = mix(col, col * vec3(.42, .55, .78), uNight);
  gl_FragColor = vec4(col, alpha);
}`;

  /* rings: how steep the water stands, to the right and left, down and up */
  const RING_AT = 'attribute vec2 aAt, aIn, aHow;\nvarying vec2 vIn, vHow;\nuniform vec2 uSize;\nvoid main() { vIn = aIn; vHow = aHow; vec2 at = aAt / uSize * 2. - 1.; gl_Position = vec4(at.x, -at.y, 0, 1); }';
  const RING = `precision highp float;
varying vec2 vIn, vHow;
void main() {
  float r = length(vIn), from = r - vHow.x, soft = 13. + vHow.x * .075;
  float s = sin(from * (.36 - min(.14, vHow.x * .00045))) * exp(-from * from / (2. * soft * soft)) * vHow.y;
  vec2 g = vIn / max(r, .001) * s;
  gl_FragColor = vec4(max(g, 0.), max(-g, 0.));
}`;

  /* the surface */
  const TOPMOST = TOP + NOISE + `
uniform sampler2D uBed, uRings;
uniform vec3 uSun, uFrom;
uniform vec4 uHold;
uniform float uCalm, uUp, uBend;
vec3 bed(vec2 p) { vec2 at = clamp(p / uSize, .001, .999); return texture2D(uBed, vec2(at.x, 1. - at.y)).rgb; }
float lace(vec2 p) {  // light, bent by the waves above
  float t = uTime * .33 + 23.; vec2 i = p; float c = 1.;
  for (int n = 1; n < 4; n++) { float s = t * (1. - 3.5 / float(n + 1)); i = p + vec2(cos(s - i.x) + sin(s + i.y), sin(s - i.y) + cos(s + i.x)); c += 1. / length(vec2(p.x / (sin(i.x + s) / .005), p.y / (cos(i.y + s) / .005))); }
  c = 1.17 - pow(c / 3., 1.4); return pow(abs(c), 8.);
}
void main() {
  vec2 p = vAt; vec4 map = texture2D(uRings, vec2(p.x / uSize.x, 1. - p.y / uSize.y));
  vec2 ring = map.xy - map.zw;
  vec2 slow = vec2(sin(p.y * .017 + uTime * .9) + sin(p.y * .041 - uTime * 1.3 + p.x * .011), sin(p.x * .013 - uTime * .8) + sin(p.x * .034 + uTime * 1.1 + p.y * .017)) * uCalm;
  vec2 by = max(uHold.xy - p, p - uHold.xy - uHold.zw); float words = smoothstep(26., -14., max(by.x, by.y));
  vec2 bent = (ring * 13. + slow * .5) * mix(1., uBend, words);
  vec3 col = vec3(bed(p + bent * 1.07).r, bed(p + bent).g, bed(p + bent * .93).b);
  vec2 q = mod((p + bent * 2.) * .0105, 6.28318) - 250.;
  float light = lace(q);
  float near = exp(-length(p - uSun.xy) / uSun.z * .42) * uUp;
  col += mix(vec3(.10, .27, .28), uFrom * .55, near) * light * (.30 + .26 * near) * (.35 + .9 * noise(p * .0042 + uTime * .03)) * mix(1., .6, uNight);
  // glints on the rings
  vec3 n = normalize(vec3(-(ring * 1.5 + slow * .012), 1.));
  vec2 to = normalize(uSun.xy - p + .01);
  float warm = pow(max(0., dot(n, normalize(vec3(to * .62, .78)))), 22.) * smoothstep(.02, .16, length(ring));
  float cool = pow(max(0., dot(n, normalize(vec3(-.35, -.62, .70)))), 20.) * smoothstep(.02, .16, length(ring));
  col += mix(vec3(.62, .74, .76), uFrom * 1.15, .75) * warm * (.13 + .55 * near) * mix(1., .25, uNight) + vec3(.60, .74, .78) * cool * .26;
  vec2 c = p / uSize - .5;
  col *= 1. - .38 * smoothstep(.30, .84, length(c * vec2(1., .92)));
  col += (hash(p + fract(uTime) * 61.) - .5) * .018;
  gl_FragColor = vec4(col, 1);
}`;

  /* ---- a koi as triangles ---- */
  const SPINE = 34, MARGIN = 1.34, WIDE = [[-.62, .02], [-.52, .24], [-.34, .42], [0, .60], [1, .84], [2, .98], [3, 1], [4, .98], [5, .92], [6, .82], [7, .69], [8, .55], [9, .42], [10, .31], [11, .22]];
  const TAIL = [15, 7], FINS = [[2.7, .25, 1, .95], [2.7, .25, -1, .95], [6.6, .13, 1, .62], [6.6, .13, -1, .62]], FIN = [7, 4];
  const along = Array.from({ length: SPINE }, (_, i) => { const t = i / (SPINE - 1); return t < .22 ? mix(-.62, .5, (t / .22) ** 1.5) : mix(.5, 11, (t - .22) / .78); });
  const broad = along.map(s => { const i = Math.max(1, WIDE.findIndex(([at]) => at >= s)), [a, b] = [WIDE[i - 1], WIDE[i]]; return mix(a[1], b[1], clamp((s - a[0]) / (b[0] - a[0]))); });
  const COUNT = SPINE * 2 + TAIL[0] * TAIL[1] + FINS.length * FIN[0] * FIN[1], EACH = 8;
  const order = [];
  const grid = (from, across, out) => { for (let i = 0; i < across - 1; i++) for (let j = 0; j < out - 1; j++) { const a = from + i * out + j; order.push(a, a + 1, a + out, a + 1, a + out + 1, a + out); } };
  const TAIL_FROM = SPINE * 2, FIN_FROM = TAIL_FROM + TAIL[0] * TAIL[1];
  FINS.forEach((_, n) => grid(FIN_FROM + n * FIN[0] * FIN[1], FIN[0], FIN[1]));
  grid(TAIL_FROM, TAIL[0], TAIL[1]);
  grid(0, SPINE, 2);

  const shape = (koi, into) => {
    const long = koi.long * koi.size, spine = koi.joints, last = spine.length - 1;
    const wave = spine.map(([x, y], j) => {
      const a = spine[Math.max(0, j - 1)], b = spine[Math.min(last, j + 1)], far = Math.hypot(a[0] - b[0], a[1] - b[1]) || 1;
      const out = Math.sin(koi.beat - j * .55) * j * j * .022 * (long / 80);
      return [x - (a[1] - b[1]) / far * out, y + (a[0] - b[0]) / far * out];
    });
    const point = s => {
      if (s <= 0) { const [a, b] = wave, far = Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, gap = long / 12; return [a[0] + (a[0] - b[0]) / far * -s * gap, a[1] + (a[1] - b[1]) / far * -s * gap]; }
      const i = Math.min(last - 1, Math.floor(s)), t = s - i, [p0, p1, p2, p3] = [wave[Math.max(0, i - 1)], wave[i], wave[i + 1], wave[Math.min(last, i + 2)]];
      return [0, 1].map(n => .5 * (2 * p1[n] + (p2[n] - p0[n]) * t + (2 * p0[n] - 5 * p1[n] + 4 * p2[n] - p3[n]) * t * t + (3 * p1[n] - p0[n] - 3 * p2[n] + p3[n]) * t * t * t));
    };
    const side = s => { const a = point(s - .25), b = point(s + .25), far = Math.hypot(a[0] - b[0], a[1] - b[1]) || 1; return [-(a[1] - b[1]) / far, (a[0] - b[0]) / far]; };
    let at = 0;
    const put = (x, y, u, v, sx, sy, a, kind) => { into[at++] = x; into[at++] = y; into[at++] = u; into[at++] = v; into[at++] = sx; into[at++] = sy; into[at++] = a; into[at++] = kind; };
    along.forEach((s, i) => {
      const [x, y] = point(s), [nx, ny] = side(s), half = broad[i] * long * .104;
      for (const v of [-MARGIN, MARGIN]) put(x + nx * half * v, y + ny * half * v, (s + .62) / 11.62, v, nx, ny, half, 0);
    });
    const end = point(10.4), before = point(8.6), way = Math.atan2(end[1] - before[1], end[0] - before[0]);
    for (let i = 0; i < TAIL[0]; i++) {
      const a = i / (TAIL[0] - 1), turn = a * 2 - 1, reach = long * .33 * (.50 + .50 * Math.abs(turn) ** .9) * (1 - .10 * Math.max(0, Math.abs(turn) - .8) * 5);
      for (let j = 0; j < TAIL[1]; j++) {
        const r = j / (TAIL[1] - 1), bend = way + turn * (.62 - .16 * r) + Math.sin(koi.beat - 6.2 - r * 1.5) * .46 * r;
        put(end[0] + Math.cos(bend) * reach * r, end[1] + Math.sin(bend) * reach * r, a, r, 0, 0, 96, 2);
      }
    }
    for (const [s, big, hand, open] of FINS) {
      const [x, y] = point(s), [nx, ny] = side(s), half = broad[Math.round(4 + s * 2.6)] * long * .104 * .72, root = [x + nx * half * hand, y + ny * half * hand];
      const back = Math.atan2(-nx, ny) , flap = Math.sin(koi.beat * .62 + s) * .22, front = long * .05 * (big > .2 ? 1 : .6);
      const lean = [ny, -nx];  // towards the head
      const out = Math.atan2(ny * hand, nx * hand), aft = Math.atan2(nx, -ny), between = Math.atan2(Math.sin(aft - out), Math.cos(aft - out));
      for (let i = 0; i < FIN[0]; i++) {
        const a = i / (FIN[0] - 1), turn = out + between * (.10 + flap * .5 + a * open), reach = long * big * (1 - .42 * a * a) * (.86 + .14 * Math.sin(a * 3.1));
        for (let j = 0; j < FIN[1]; j++) {
          const r = j / (FIN[1] - 1), base = (1 - r) * (.5 - a) * 2 * front;
          put(root[0] + lean[0] * base + Math.cos(turn) * reach * r, root[1] + lean[1] * base + Math.sin(turn) * reach * r, a, r, 0, 0, 50, 1);
        }
      }
      void back;
    }
    return into;
  };

  const rgb = hex => [1, 3, 5].map(at => parseInt(hex.slice(at, at + 2), 16) / 255);
  /** What each koi wears: body, patches, ink, how much ink. */
  UP.COATS = [
    ['#f4e9dc', '#e2512a', '#241a1c', -.30], ['#f1d9b6', '#e88a2c', '#241a1c', -.30], ['#efe6dc', '#cf3a2b', '#1c1719', -.02],
    ['#e9a04a', '#f0b765', '#241a1c', -.30], ['#3a3032', '#d8472c', '#191417', -.06], ['#f0e7de', '#e2512a', '#241a1c', -.30],
  ];

  UP.Water = class {
    /** sun: {x, y, r} in the canvas; words: elements whose text lies in the water */
    constructor(canvas, { ink = '#f3e5d6', rings = 96, budget = 2.3e6 } = {}) {
      const how = { alpha: false, antialias: false, depth: false, stencil: false };
      const gl = this.gl = canvas.getContext('webgl', how) || canvas.getContext('experimental-webgl', how);
      if (!gl) throw new Error('no WebGL');
      Object.assign(this, { canvas, ink: rgb(ink), most: rings, budget, finer: 1, time: 0, wide: 1, tall: 1, scale: 1, rings: [], fish: [], pads: [], sun: { x: 0, y: 0, r: 100 }, look: [0, 0], shut: 0, up: 1, warm: 1, plum: 1, night: 0, petals: [], seen: 0, loose: 0, drop: 0, box: null, from: rgb('#ff7a30'), to: rgb('#ff5478') });
      this.made = {};
      const program = (name, vs, fs) => {
        const made = gl.createProgram();
        for (const [type, text] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
          const one = gl.createShader(type);
          gl.shaderSource(one, text);
          gl.compileShader(one);
          if (!gl.getShaderParameter(one, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(`${name}: ${gl.getShaderInfoLog(one)}`);
          gl.attachShader(made, one);
        }
        ['aAt', 'aIn', 'aSide', 'aHow'].forEach((attribute, i) => gl.bindAttribLocation(made, i, attribute));
        gl.linkProgram(made);
        if (!gl.getProgramParameter(made, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(`${name}: ${gl.getProgramInfoLog(made)}`);
        const places = {};
        this.made[name] = values => {
          gl.useProgram(made);
          for (const key in values) {
            const place = key in places ? places[key] : places[key] = gl.getUniformLocation(made, key), value = values[key];
            if (place === null) continue;
            if (key === 'uBed' || key === 'uRings' || key === 'uWords') gl.uniform1i(place, value);
            else if (typeof value === 'number') gl.uniform1f(place, value);
            else gl[`uniform${value.length}f`](place, ...value);
          }
        };
      };
      program('bed', PLACE, BED);
      program('words', PLACE, WORDS);
      program('koi', KOI_AT, KOI);
      program('pad', PLACE, PAD);
      program('ring', RING_AT, RING);
      program('top', PLACE, TOPMOST);
      this.sheet = gl.createBuffer();
      this.bodies = gl.createBuffer();
      this.order = gl.createBuffer();
      this.waves = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.order);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(order), gl.STATIC_DRAW);
      this.corners = new Float32Array(COUNT * EACH);
      this.drops = new Float32Array(rings * 6 * 6);
      this.inFront = this.target(1);
      this.ringMap = this.target(1);
      this.letters = gl.createTexture();
      this.gone = false;
      canvas.addEventListener('webglcontextlost', event => { event.preventDefault(); this.gone = true; this.onGone?.(); });
    }
    target() {
      const { gl } = this, texture = gl.createTexture(), frame = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      this.soft();
      return { texture, frame, wide: 0, tall: 0 };
    }
    soft() {
      const { gl } = this;
      for (const [key, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, key, value);
    }
    sized(target, wide, tall) {
      const { gl } = this;
      if (target.wide === wide && target.tall === tall) return;
      Object.assign(target, { wide, tall });
      gl.bindTexture(gl.TEXTURE_2D, target.texture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, wide, tall, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, target.frame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, target.texture, 0);
    }
    /** The size of the water on the page. */
    resize(wide, tall) {
      const dense = clamp(window.devicePixelRatio || 1, 1.25, 2.5);
      this.wide = wide;
      this.tall = tall;
      this.scale = Math.min(dense, Math.sqrt(this.budget / (wide * tall))) * this.finer;
      const [w, h] = [Math.max(2, Math.round(wide * this.scale)), Math.max(2, Math.round(tall * this.scale))];
      if (this.canvas.width !== w || this.canvas.height !== h) { this.canvas.width = w; this.canvas.height = h; }
      this.sized(this.inFront, w, h);
      this.sized(this.ringMap, Math.ceil(wide / 2), Math.ceil(tall / 2));
    }
    /** Puts words into the water, exactly where the page has them: [{ text, x, y, wide, tall, font, size, space }] */
    say(lines) {
      const { gl } = this, sharp = this.scale, pad = 6;
      const left = Math.min(...lines.map(line => line.x)) - pad, top = Math.min(...lines.map(line => line.y)) - pad;
      const wide = Math.max(...lines.map(line => line.x + line.wide)) + pad - left, tall = Math.max(...lines.map(line => line.y + line.tall)) + pad * 2 - top;
      const sheet = document.createElement('canvas');
      sheet.width = Math.ceil(wide * sharp);
      sheet.height = Math.ceil(tall * sharp);
      const pen = sheet.getContext('2d');
      pen.scale(sharp, sharp);
      pen.fillStyle = '#fff';
      pen.textBaseline = 'alphabetic';
      for (const { text, x, y, tall: high, font, size, space } of lines) {
        pen.font = font;
        const all = pen.measureText(text), up = all.fontBoundingBoxAscent ?? size * .88, down = all.fontBoundingBoxDescent ?? size * .24;
        const base = y - top + (high - up - down) / 2 + up;
        [...text].forEach((letter, i) => pen.fillText(letter, x - left + pen.measureText(text.slice(0, i + 1)).width - pen.measureText(letter).width + i * space, base));
      }
      gl.bindTexture(gl.TEXTURE_2D, this.letters);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, sheet);
      this.soft();
      this.box = [left, top, sheet.width / sharp, sheet.height / sharp];
      this.bend = clamp(Math.max(...lines.map(line => line.size)) / 245, .2, .6);  // small letters would fall apart
    }
    /** A ring from here, this far out, this strong. */
    ring(x, y, far = 120, much = .6, long = 2.1) {
      if (this.rings.length >= this.most) this.rings.shift();
      this.rings.push({ x, y, far, much, long, age: 0 });
    }
    tick(dt) {
      this.time += dt;
      for (let i = this.rings.length; i--;) if ((this.rings[i].age += dt) > this.rings[i].long) this.rings.splice(i, 1);
    }
    square(x, y, x2, y2) {
      const { gl } = this;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.sheet);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([x, y, x2, y, x, y2, x, y2, x2, y, x2, y2]), gl.DYNAMIC_DRAW);
      this.takes(8, [2]);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
    takes(stride, parts) {
      const { gl } = this;
      let from = 0;
      for (let i = 0; i < 4; i++) {
        if (parts[i]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, parts[i], gl.FLOAT, false, stride, from); from += parts[i] * 4; } else gl.disableVertexAttribArray(i);
      }
    }
    draw() {
      const { gl, made, wide, tall, sun } = this;
      if (this.gone || wide < 2) return;
      const all = { uSize: [wide, tall], uTime: this.time % 600, uNight: this.night, uSun: [sun.x, sun.y, sun.r], uFrom: this.from, uTo: this.to, uUp: this.up, uPixel: 1 / this.scale };
      /* rings */
      const { drops } = this;
      let n = 0;
      for (const { x, y, far, much, long, age } of this.rings) {
        const part = age / long, front = far * (1 - (1 - part) ** 1.6), power = much * (1 - part) ** 1.4 * Math.min(1, age * 14), half = front + 40 + front * .23;
        for (const [cx, cy] of [[-1, -1], [1, -1], [-1, 1], [-1, 1], [1, -1], [1, 1]]) { drops.set([x + cx * half, y + cy * half, cx * half, cy * half, front, power], n); n += 6; }
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.ringMap.frame);
      gl.viewport(0, 0, this.ringMap.wide, this.ringMap.tall);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      if (n) {
        gl.blendFunc(gl.ONE, gl.ONE);
        made.ring({ uSize: [wide, tall] });
        gl.bindBuffer(gl.ARRAY_BUFFER, this.waves);
        gl.bufferData(gl.ARRAY_BUFFER, drops.subarray(0, n), gl.DYNAMIC_DRAW);
        const stride = 24;
        [[0, 0], [1, 8], [3, 16]].forEach(([i, from]) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 2, gl.FLOAT, false, stride, from); });
        gl.disableVertexAttribArray(2);
        gl.drawArrays(gl.TRIANGLES, 0, n / 6);
      }
      /* what lies in the water */
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.inFront.frame);
      gl.viewport(0, 0, this.inFront.wide, this.inFront.tall);
      gl.disable(gl.BLEND);
      made.bed({ ...all, uLook: this.look, uShut: this.shut, uWarm: this.warm, uPlum: this.plum });
      this.square(0, 0, wide, tall);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      const swim = under => this.fish.forEach(koi => { if (!!koi.under === under && koi.deep < .98) this.koi(koi, all); });
      swim(true);
      if (this.box && this.seen > .004) {
        const [x, y, w, h] = this.box;
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, this.letters);
        made.words({ ...all, uWords: 0, uBox: this.box, uInk: this.ink.map((v, i) => v * mix(1, [.62, .72, .9][i], this.night)), uSeen: this.seen, uLoose: this.loose, uDrop: this.drop });
        this.square(x - 30, y - 30, x + w + 30, y + h + 30);
      }
      swim(false);
      for (const shade of [1, 0]) for (const pad of this.pads) {
        const off = shade ? pad.r * .16 : 0;
        made.pad({ ...all, uPad: [pad.x + off, pad.y + off * 1.5, pad.r, pad.a + Math.sin(this.time * .5 + pad.a) * .05], uShade: shade, uKind: 0 });
        const r = pad.r * 1.16;
        this.square(pad.x + off - r, pad.y + off * 1.5 - r, pad.x + off + r, pad.y + off * 1.5 + r);
      }
      for (const shade of [1, 0]) for (const { x, y, r, a, flat } of this.petals) {
        const off = shade * r * .5;
        made.pad({ ...all, uPad: [x + off, y + off * 1.5, r, a], uShade: shade, uKind: 1, uFlat: flat });
        this.square(x + off - r, y + off * 1.5 - r, x + off + r, y + off * 1.5 + r);
      }
      /* and the surface */
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.disable(gl.BLEND);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.ringMap.texture);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.inFront.texture);
      made.top({ ...all, uBed: 0, uRings: 1, uCalm: 1, uBend: this.bend || 1, uHold: this.box && this.seen > .5 ? this.box : [-9e3, -9e3, 1, 1] });
      this.square(0, 0, wide, tall);
    }
    koi(koi, all) {
      const { gl, made } = this, long = koi.long * koi.size, coat = koi.coat || UP.COATS[0];
      koi.worn ||= coat.slice(0, 3).map(rgb);
      shape(koi, this.corners);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.bodies);
      gl.bufferData(gl.ARRAY_BUFFER, this.corners, gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.order);
      const wears = { ...all, uBody: koi.worn[0], uRed: koi.worn[1], uDark: koi.worn[2], uInkier: coat[3], uWater: [.030, .062, .072], uLong: long, uSeed: koi.seed || 0, uDeep: koi.deep || 0 };
      for (const shade of [1, 0]) {
        made.koi({ ...wears, uShade: shade, uShift: shade ? [long * .07, long * .13] : [0, 0] });
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bodies);
        this.takes(EACH * 4, [2, 2, 2, 2]);
        gl.drawElements(gl.TRIANGLES, order.length, gl.UNSIGNED_SHORT, 0);
      }
    }
  };
}
