// what a task did, in the main window's words (lib/jarvis/did.ts): node did_words.mjs <did.ts>, a list of records as JSON on stdin
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'

const page = await import('data:text/javascript,' + encodeURIComponent(stripTypeScriptTypes(readFileSync(process.argv[2], 'utf8'))))
console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(did => page.stepsOf(did))))
