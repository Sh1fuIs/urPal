export type Quota = { requests: number; estimate: number; resets: string; limited: string[]; backup_ready: boolean }
export type Contact = { app: string; alias: string; address: string }
/** A finished task (past_tasks.py). undo: "now", urPal puts it back itself; "ask", it does so in the app, with its cards; "": it can't be undone. */
export type Done = { id: number; request: string; answer: string; did: string; when: number; undo: 'now' | 'ask' | ''; undone: boolean; again: boolean }
export type UpdateInfo = { current: string; enabled: boolean; latest?: string; newer?: boolean }

export async function library<T>(action: string, fields: Record<string, unknown> = {}): Promise<T> {
  const response = await fetch('/library', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, ...fields }),
  })
  const data = await response.json().catch(() => ({ message: 'urPal sent an unreadable answer.' }))
  if (!response.ok) throw new Error(data.message || 'Something went wrong. Try again.')
  return data as T
}
