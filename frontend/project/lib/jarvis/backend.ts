import { JARVIS_BACKEND_URL } from './config'
import type { JarvisEvent } from './contract'

/** One event of a line. A line that can't be read is left out: it ended the whole task with "Couldn't reach urPal". */
function eventOf(line: string): JarvisEvent | null {
  if (!line.trim()) return null
  try {
    return JSON.parse(line) as JarvisEvent
  } catch {
    console.warn('urPal: a line from the backend could not be read', line.length)
    return null
  }
}

async function* readEventLines(response: Response): AsyncGenerator<JarvisEvent> {
  if (!response.body) throw new Error('urPal sent an empty response.')

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffered = ''

  for (;;) {
    const { value, done } = await reader.read()
    if (done) break

    buffered += value
    const lines = buffered.split('\n')
    buffered = lines.pop() ?? ''

    for (const line of lines) {
      const event = eventOf(line)
      if (event) yield event
    }
  }

  const event = eventOf(buffered)
  if (event) yield event
}

/** fast: sent from Fast urPal, so it's done over Gemini Live (backend live_mode.py). */
let askedReady = 0

/** The first letters of a request: urPal connects to Gemini meanwhile, so the task begins at once after Enter. Nothing that's typed goes along. */
export function getReady() {
  if (Date.now() - askedReady < 60_000) return
  askedReady = Date.now()
  void fetch(`${JARVIS_BACKEND_URL}/ready`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {})
}

/** What a spoken Fast task sends as its prompt: the words heard replace it (see live_mode.py). */
export const VOICE_PROMPT = '(spoken)'

/** fast: a Fast urPal task; 'voice': one said out loud, the microphone streaming to Gemini Live while it runs. undo: the number of the earlier task it takes back. */
export async function* sendPrompt(prompt: string, signal: AbortSignal, questionId?: string, fast: boolean | 'voice' = false, undo?: number): AsyncGenerator<JarvisEvent> {

  askedReady = 0
  const response = await fetch(`${JARVIS_BACKEND_URL}/${questionId ? 'answer' : 'chat'}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(questionId ? { id: questionId, answer: prompt } : fast ? { prompt, mode: fast === 'voice' ? 'voice' : 'fast', undo } : { prompt }),
    signal,
  })
  if (!response.ok) throw new Error(`urPal responded with ${response.status}.`)

  yield* readEventLines(response)
}

