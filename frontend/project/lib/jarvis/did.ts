/** What a task did, as its record has it (live_mode.what_it_did), in plain words and by window:
 *  "saved C:\a\Trip.docx; [in Trip plan - Word] click 'Bold'; keyboard: ctrl+b, 'hello' into 'Title' enter". */
export type Part = { place: string; steps: string[] }

// Where one step ends and the next begins: a typed text can hold "; " too.
const NEXT = /; (?=(?:\[in [^\]]*\] )?(?:keyboard: |[a-z]+(?: [a-z]+)* '))/
const SAYS: Record<string, string> = {
  click: 'Clicked', drag: 'Dragged', scroll: 'Scrolled', 'open app': 'Opened', 'open url': 'Opened',
  'go to': 'Went to', 'switch window': 'Went to', 'close windows': 'Closed', 'place windows': 'Placed', 'find on page': 'Looked for', 'press keys': 'Pressed', 'type text': 'Typed',
}
// A quote inside a text is not its end.
const KEY_STEP = /'((?:[^']|'(?!,|$| into '| enter))*)'(?: into '([^']*)')?( enter)?|[^,']+/g

const first = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)
const keys = (pressed: string) => pressed.trim().split(/(?<=[^+])\+(?=.)/).map(key => first(key.trim())).join(' + ')

function typed(text: string) {
  if (/its words left out here\)$/.test(text)) return 'the message'
  if (/^\(words left out here\)$/.test(text)) return 'something private'
  return `“${text.replace(/ \[\.\.\. shortened only in this list[^\]]*\] /, ' … ')}”`
}

/** One step: "click 'Bold'" is "Clicked Bold". */
export function inWords(step: string) {
  if (step.startsWith('keyboard: ')) {
    const all = [...step.slice(10).matchAll(KEY_STEP)].filter(part => part[0].trim())
    return first(all.map(([whole, text, into, enter]) => text === undefined ? `pressed ${keys(whole)}` : `typed ${typed(text)}${into ? ` into ${into}` : ''}${enter ? ', then Enter' : ''}`).join(', '))
  }
  const [, name, what, more] = /^([a-z]+(?: [a-z]+)*) '([^]*)'( \([^)]*\))?$/.exec(step) ?? []
  if (!name) return first(step)
  const thing = name === 'press keys' ? keys(what) : name === 'type text' ? typed(what) : name === 'open url' ? what.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '') : what.replace(/', '/g, ', ')
  return `${more === ' (double)' ? 'Double-clicked' : SAYS[name] ?? first(name)} ${thing}`.trim()
}

export function stepsOf(did: string): { earlier: boolean; parts: Part[] } {
  const parts: Part[] = [], earlier = did.includes('(earlier steps left out) ')
  const [, files, rest] = /^(?:saved ([^]*?); )?([^]*)$/.exec(did.replace('(earlier steps left out) ', '')) ?? []
  for (const one of rest ? rest.split(NEXT) : []) {
    const [, place, step] = /^(?:\[in ([^\]]*)\] )?([^]*)$/.exec(one)!
    if (!parts.length || place !== undefined && place !== parts.at(-1)!.place) parts.push({ place: place ?? '', steps: [] })
    if (step) parts.at(-1)!.steps.push(inWords(step))
  }
  if (files) parts.push({ place: '', steps: files.split(/, (?=[A-Za-z]:\\|\\\\)/).map(file => `Saved ${file.split(/[\\/]/).at(-1)}`) })
  return { earlier, parts: parts.filter(part => part.steps.length) }
}
