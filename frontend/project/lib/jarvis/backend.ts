import { JARVIS_BACKEND_URL } from './config'
import type { JarvisEvent } from './contract'

async function* readEventLines(response: Response): AsyncGenerator<JarvisEvent> {
  if (!response.body) throw new Error('Jarvis sent an empty response.')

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

export async function* sendPrompt(prompt: string, signal: AbortSignal, questionId?: string): AsyncGenerator<JarvisEvent> {

  const response = await fetch(`${JARVIS_BACKEND_URL}/${questionId ? 'answer' : 'chat'}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(questionId ? { id: questionId, answer: prompt } : { prompt }),
    signal,
  })
  if (!response.ok) throw new Error(`Jarvis responded with ${response.status}.`)

  yield* readEventLines(response)
}

