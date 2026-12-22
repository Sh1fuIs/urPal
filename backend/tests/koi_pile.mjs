// The real koi-pond.ts without a screen (test_koi.py): how often do two koi lie over each other, or three crowd one place?
import { pathToFileURL } from 'node:url'

let now = 0, next = null
globalThis.window = { matchMedia: () => ({ matches: false }), requestAnimationFrame: f => { next = f; return 1 }, cancelAnimationFrame: () => { next = null },
  devicePixelRatio: 1, addEventListener() {}, removeEventListener() {} }
Object.defineProperty(globalThis, 'performance', { value: { now: () => now } })
const { KoiPond } = await import(pathToFileURL(process.argv[2]))

const element = (width, height) => ({ dataset: {}, clientWidth: width, clientHeight: height, width: 0, height: 0, getContext: () => null, addEventListener() {},
  removeEventListener() {}, querySelectorAll: () => [], getBoundingClientRect: () => ({ left: 0, top: 0, width, height }) })
const run = (ms, each) => { for (let t = 0; t < ms; t += 16) { now += 16; const f = next; next = null; f?.(now); each?.() } }
const found = {}
const watch = (pond, name) => () => {
  const { room } = pond, sum = found[name] ??= { pictures: 0, over: 0, pile: 0, curled: 0, seen: 0 }
  const seen = pond.koi.filter(({ painted, joints: { 4: [x, y] } }) => painted > .5 && x > room.left && x < room.left + room.width && y > 0 && y < room.height)
  const near = (a, b) => a.joints.slice(0, 9).some(([x, y]) => b.joints.slice(0, 9).some(([u, v]) => Math.hypot(x - u, y - v) < 11))
  const by = ({ joints: { 4: [x, y] } }) => seen.filter(({ joints: { 4: [u, v] } }) => Math.hypot(x - u, y - v) < 62).length
  sum.pictures++
  sum.seen += seen.length
  sum.curled += seen.some(({ long, size, joints: { 0: [x, y], 9: [u, v] } }) => Math.hypot(x - u, y - v) < long * size * .36)
  sum.over += seen.some((a, i) => seen.slice(i + 1).some(b => near(a, b)))
  sum.pile += seen.some(koi => by(koi) > 2)
}
for (let turn = 0; turn < 24; turn++) {
  for (const kind of ['mic', 'typed', 'orb']) {
    const island = element(330, 56), pond = new KoiPond(element(490, 200), element(490, 200), island, 'sunset')
    now += 1000
    if (kind !== 'orb') { pond.box({ top: 0, height: 56 }); run(700 + turn * 431) }
    Object.assign(island, { clientWidth: 400, clientHeight: 186 })
    pond.open(kind === 'orb' ? null : { x: 136, y: 28, ball: 19.5 }, true)
    pond.setPhase(kind === 'typed' ? 'work' : 'talk')
    run(3000, watch(pond, kind + ' opens'))
    run(9000, watch(pond, kind))
    pond.pointer = [80 + turn * 11, 90 + turn * 13 % 80]
    run(9000, watch(pond, kind + ' with the pointer in it'))
    next = null
  }
  const card = new KoiPond(element(490, 200), element(490, 200), element(352, 300), 'sunset')
  card.card(352, 300, [20, 52])
  run(9000, watch(card, 'card'))
  next = null
}
for (const sum of Object.values(found)) for (const part of ['over', 'pile', 'curled', 'seen']) sum[part] /= sum.pictures
console.log(JSON.stringify(found))
