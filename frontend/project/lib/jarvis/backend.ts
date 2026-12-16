import { JARVIS_BACKEND_URL } from './config'
import type { JarvisEvent } from './contract'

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
      if (line.trim()) yield JSON.parse(line) as JarvisEvent
    }
  }

  if (buffered.trim()) yield JSON.parse(buffered) as JarvisEvent
}

/** fast: sent from Fast urPal, so it's done over Gemini Live (backend live_mode.py). */
/** What a spoken Fast task sends as its prompt: the words heard replace it (see live_mode.py). */
export const VOICE_PROMPT = '(spoken)'

/** fast: a Fast urPal task; 'voice': one said out loud, the microphone streaming to Gemini Live while it runs. */
export async function* sendPrompt(prompt: string, signal: AbortSignal, questionId?: string, fast: boolean | 'voice' = false): AsyncGenerator<JarvisEvent> {

  const response = await fetch(`${JARVIS_BACKEND_URL}/${questionId ? 'answer' : 'chat'}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(questionId ? { id: questionId, answer: prompt } : fast ? { prompt, mode: fast === 'voice' ? 'voice' : 'fast' } : { prompt }),
    signal,
  })
  if (!response.ok) throw new Error(`urPal responded with ${response.status}.`)

  yield* readEventLines(response)
}

