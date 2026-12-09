import { useState, type FormEvent } from 'react'
import { Branded } from './wordmark'

export function DiscordConnection({ onConnected }: { onConnected: () => void }) {
  const [expanded, setExpanded] = useState(false)
  const [token, setToken] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState('')

  async function connect(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setResult('Checking your bot with Discord…')
    try {
      const response = await fetch('/discord/connect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: token.trim() }),
      })
      const data = await response.json()
      setResult(data.message)
      if (response.ok) {
        setToken('')
        setExpanded(false)
        onConnected()
      }
    } catch {
      setResult('Could not reach urPal. Reopen the app and try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="space-y-2 border-t border-white/10 pt-4">
      <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
        className="rounded-full bg-white/10 px-3 py-2 text-xs font-semibold text-white hover:bg-white/20">Connect Discord bot</button>
      {expanded && (
        <form onSubmit={connect} className="space-y-3">
          <label className="block">Bot token
            <input type="password" value={token} autoComplete="off" onChange={e => setToken(e.target.value)}
              className="mt-1 block w-full rounded-lg bg-white/10 px-3 py-2 text-white" />
          </label>
          <button disabled={busy || !token.trim()} className="rounded-full bg-sky-200 px-3 py-2 text-xs font-semibold text-black disabled:opacity-50">Save connection</button>
        </form>
      )}
      <p role="status"><Branded text={result} /></p>
    </section>
  )
}
