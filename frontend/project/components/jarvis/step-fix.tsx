import { useState } from 'react'
import type { SkipHelp } from '@/lib/jarvis/contract'
import { DiscordConnection } from './discord-connection'
import { Branded } from './wordmark'

type Props = {
  help: SkipHelp
  isWorking: boolean
  onAnswer: (id: string, answer: string) => void
  onEdit: (text?: string) => void
}

export function StepFix({ help, isWorking, onAnswer, onEdit }: Props) {
  const [answer, setAnswer] = useState(help.fix?.kind === 'clarify' ? help.fix.savedAnswer ?? '' : '')
  const [connected, setConnected] = useState(false)
  const [opening, setOpening] = useState(false)
  const [feedback, setFeedback] = useState('')
  const { fix } = help
  const button = 'rounded-full bg-sky-200 px-3 py-2 text-xs font-semibold text-zinc-950 hover:bg-sky-100 disabled:opacity-50'

  async function openSettings(id: string) {
    setOpening(true)
    setFeedback('')
    try {
      const response = await fetch('/fix/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
      })
      setFeedback(response.ok ? 'Settings opened. Review access there.' : 'Windows could not open these settings.')
    } catch {
      setFeedback('urPal could not open Settings.')
    } finally {
      setOpening(false)
    }
  }

  if (fix?.kind === 'clarify') {
    return (
      <form className="space-y-4 text-sm leading-relaxed" onSubmit={event => {
        event.preventDefault()
        if (answer.trim() && !isWorking) onAnswer(fix.id, answer.trim())
      }}>
        <label htmlFor="clarification-answer" className="block font-medium text-sky-200">{fix.question}</label>
        <textarea id="clarification-answer" autoFocus rows={3} maxLength={4000} value={answer}
          readOnly={Boolean(fix.savedAnswer)} placeholder="Your answer…"
          onChange={event => setAnswer(event.target.value)}
          className="block w-full resize-y rounded-xl bg-white/10 px-3 py-2 text-white outline-none focus:ring-2 focus:ring-sky-300" />
        <p className="text-xs text-zinc-400">Saved on this PC and shared with Gemini for relevant requests.</p>
        <button type="submit" className={button} disabled={isWorking || !answer.trim()}>
          {fix.savedAnswer ? 'Retry with saved answer' : 'Save and continue'}
        </button>
      </form>
    )
  }

  return (
    <div className="space-y-4 text-sm leading-relaxed text-zinc-300">
      <p>{help.reason}</p>
      {help.preview && <p className="whitespace-pre-wrap rounded-xl bg-white/10 px-4 py-3 text-white">{help.preview}</p>}
      {fix?.kind === 'settings' && (
        <button type="button" className={button} disabled={opening} onClick={() => openSettings(fix.id)}>
          {opening ? 'Opening…' : fix.label}
        </button>
      )}
      {fix?.kind === 'connection' && !connected && <DiscordConnection onConnected={() => setConnected(true)} />}
      {(fix?.kind === 'send' || (fix?.kind === 'connection' && connected)) && fix.requestId && (
        <button type="button" disabled={isWorking} className={button}
          onClick={() => fix.requestId && onAnswer(fix.requestId, 'Send')}>Send Discord message</button>
      )}
      {feedback && <p role="status"><Branded text={feedback} /></p>}
      {!fix && <button type="button" className={button} onClick={() => onEdit()}>Edit request</button>}
    </div>
  )
}
