// the two ends of the line between the main window and the island (lib/jarvis/pages.ts), each with its own small React: node two_pages.mjs <pages.ts>
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'

const code = stripTypeScriptTypes(readFileSync(process.argv[2], 'utf8')).replace(/^'use client'/m, '').replace(/^import .*$/gm, '')
const posted = { island: [], window: [] }, prefs = {}
globalThis.window = Object.assign(new EventTarget(), { setTimeout })
globalThis.document = Object.assign(new EventTarget(), { visibilityState: 'visible' })
async function page(name) {
  const head = `const at = globalThis.pages.${name}, { useCallback, useEffect, useRef, useState } = at.react, postToLauncher = at.post, loadPrefs = async () => {}, prefValue = name => globalThis.prefs[name] ?? ''\n`
  let states = [], refs = [], effects = [], ran = [], s = 0, r = 0, e = 0
  const same = (a, b) => a && b && a.length === b.length && a.every((one, n) => Object.is(one, b[n]))
  const react = {
    useState: first => { const n = s++; if (!(n in states)) states[n] = first; return [states[n], value => { states[n] = typeof value === 'function' ? value(states[n]) : value }] },
    useRef: first => { const n = r++; return refs[n] ??= { current: first } },
    useCallback: does => does,
    useEffect: (does, needs) => { const n = e++; if (!same(ran[n], needs)) { ran[n] = needs; effects.push([n, does]) } },
  }
  globalThis.pages ??= {}
  globalThis.prefs = prefs
  globalThis.pages[name] = { react, post: text => posted[name].push(text) }
  const made = await import('data:text/javascript,' + encodeURIComponent(head + code) + `#${name}`)
  return hook => { s = r = e = 0; const out = hook(made); for (const [, does] of effects.splice(0)) does(); return out }
}
const soon = () => new Promise(done => setTimeout(done, 30)), log = []
const island = await page('island'), main = await page('window')
let now = { agreed: false, status: 'idle', activity: '', voice: false, waiting: false, stopping: false, answers: 0 }
const does = { ask: (...a) => log.push(['ask', ...a]), voice: () => log.push(['voice']), stop: () => log.push(['stop']) }
const draw = async () => { island(made => made.useMainWindow(now, true, does)); await soon(); return main(made => made.useIsland()) }
main(made => made.useIsland())
const out = {}
out.before = [(await draw()).free, [...posted.island]]
now = { ...now, agreed: true }
out.agreed = [(await draw()).free, [...posted.island]]
let it = await draw()
out.taken = [await it.ask('Write it down'), await it.ask('Undo: it', 7), log.splice(0), posted.window.splice(0)]
for (const [name, more] of Object.entries({ working: { status: 'working' }, listening: { voice: true }, card: { waiting: true } })) {
  now = { ...now, status: 'idle', voice: false, waiting: false, ...more }
  it = await draw()
  out[name] = [it.free, await it.ask('Now'), log.splice(0), posted.window.splice(0)]
}
it.voice(); it.stop(); await soon()
out.pressed = log.splice(0)
console.log(JSON.stringify(out))
process.exit(0)
