/** Requests for the island's library (Connections, Task history, the Gemini quota card). */
export type Quota = { requests: number; estimate: number; resets: string; limited: string[]; backup_ready: boolean }
export type KeyInfo = { set: boolean; ends: string }
export type AppInfo = { id: string; name: string; ok: boolean; detail: string }
export type Contact = { app: 'whatsapp' | 'gmail'; alias: string; address: string }
export type Memory = { id: number; note: string }
export type Connections = { keys: { main: KeyInfo; backup: KeyInfo }; apps: AppInfo[]; contacts: Contact[]; memories: Memory[] }
export type PastTask = { id: number; request: string; steps: string[]; failed: boolean; started: number | null }

export async function library<T>(action: string, fields: Record<string, unknown> = {}): Promise<T> {
  const response = await fetch('/library', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, ...fields }),
  })
  const data = await response.json().catch(() => ({ message: 'Jarvis sent an unreadable answer.' }))
  if (!response.ok) throw new Error(data.message || 'Something went wrong. Try again.')
  return data as T
}
