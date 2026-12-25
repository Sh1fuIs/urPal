// reads what the backend sends with the page's own code (lib/jarvis/backend.ts), from a made-up answer in pieces: node event_lines.mjs <backend.ts>
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'

const code = stripTypeScriptTypes(readFileSync(process.argv[2], 'utf8')).replace(/^import .*$/gm, '').replaceAll('JARVIS_BACKEND_URL', "'http://nowhere'")
const page = await import('data:text/javascript,' + encodeURIComponent(code))
const pieces = JSON.parse(readFileSync(0, 'utf8'))
globalThis.fetch = async () => new Response(new ReadableStream({
  start(out) {
    for (const piece of pieces) out.enqueue(new TextEncoder().encode(piece))
    out.close()
  },
}))
console.warn = () => {}
const got = []
for await (const event of page.sendPrompt('hello', new AbortController().signal)) got.push(event)
console.log(JSON.stringify(got))
