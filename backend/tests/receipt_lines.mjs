// the page's part of the receipt (lib/jarvis/receipt.ts): node receipt_lines.mjs <receipt.ts>, on stdin as JSON a list of runs
// {does: [[method, ...] | ["wait", ms] | ["later"]], list: [the last finished task, or null, each time it's asked for], came: what the Undo brings, look}
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'
import { dirname, join } from 'node:path'

const file = process.argv[2], beside = name => join(dirname(file), name)
const read = path => stripTypeScriptTypes(readFileSync(path, 'utf8')).replace(/^import .*$/gm, '')
const AGENTS = new Function('return ' + /export const AGENTS[^=]*= (\{[^]*?\n\})/.exec(readFileSync(beside('fish.ts'), 'utf8').replace(/\r/g, ''))[1])()
const code = `const { AGENTS, postToLauncher, library, prefValue, window, Date } = globalThis.run, FAST_LOOK = 'urpal-fast-look'\n${read(beside('did.ts'))}${read(file)}`
const later = () => new Promise(done => setTimeout(done, 20)), out = []
for (const [n, run] of JSON.parse(readFileSync(0, 'utf8')).entries()) {
  let now = 1_800_000_000_000
  const posted = [], asked = [], sent = [], said = [], list = run.list ?? [null]
  globalThis.run = {
    AGENTS, postToLauncher: text => posted.push(text), prefValue: () => run.look ?? '', Date: { now: () => now },
    window: { setTimeout: (does, ms) => { now += ms; setTimeout(does) } },
    library: async (action, fields) => {
      asked.push([action, fields])
      if (action === 'undo_task' && !run.came) throw new Error('not now')
      if (action === 'undo_task') return run.came
      const last = list.length > 1 ? list.shift() : list[0]
      return { tasks: last ? [{ when: now / 1000, request: '', answer: '', undo: '', ...last }] : [] }
    },
  }
  const { receipt } = await import('data:text/javascript,' + encodeURIComponent(code) + `#${n}`)
  for (const [what, ...more] of run.does) {
    if (what === 'wait') now += more[0]
    else if (what === 'later') await later()
    else if (what === 'undo') said.push(await receipt.undo((...request) => sent.push(request)))
    else receipt[what](...more)
  }
  await later()
  out.push({ posted, asked, sent, said })
}
console.log(JSON.stringify(out))
