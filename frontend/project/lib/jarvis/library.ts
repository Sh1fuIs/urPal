/** Requests for the island's library (Connections, Task history, the Gemini quota card). */
export type Quota = { requests: number; estimate: number; resets: string; limited: string[]; backup_ready: boolean }
export type KeyInfo = { set: boolean; ends: string }
export type AppInfo = { id: string; name: string; ok: boolean; detail: string }
export type Contact = { app: string; alias: string; address: string }
export type Memory = { id: number; note: string }
export type PairedPhone = { id: string; name: string; added: number; online: boolean }
/** The phone remote (backend/remote.py): phones paired with this PC and whether one is being paired right now. */
export type RemoteInfo = { available: boolean; phones: PairedPhone[]; screenshots: boolean; pairing: boolean }
/** How urPal does things: auto picks per request, hands clicks through apps, fast uses commands. */
export type WorkStyle = 'auto' | 'hands' | 'fast'
export type Connections = { keys: { main: KeyInfo; backup: KeyInfo }; apps: AppInfo[]; contacts: Contact[]; memories: Memory[]; settings: { weather: boolean; updates: boolean; checkup: boolean; work_style?: WorkStyle; folder?: string }; remote: RemoteInfo }
export type CheckupState = 'ok' | 'slow' | 'busy' | 'quota' | 'unavailable' | 'key' | 'offline'
export type CheckupInfo = { on: boolean; requests: number; models: string[]; wait: number }
/** `chosen` goes first: the best mix of speed and capability (a Lite model counts as `handicap` seconds slower). */
export type CheckupResult = { results: { model: string; state: CheckupState; seconds: number | null }[]; chosen: string; fastest: string; handicap: number }
export type UpdateInfo = { current: string; enabled: boolean; latest?: string; newer?: boolean }
export type WeatherKind = 'clear' | 'partly' | 'cloudy' | 'fog' | 'rain' | 'snow' | 'thunder'
export type Weather = { temp: number; kind: WeatherKind; text: string; place: string }
export type Battery = { percent: number; plugged: boolean; charging: boolean }
export type Glance = { weather: Weather | null; battery: Battery | null; quota: Quota }
export type PastTask = { id: number; request: string; steps: string[]; failed: boolean; autopilot?: boolean; started: number | null; apps?: { id: string; label: string }[] }
export type AutopilotApp = { id: string; label: string; kind: string; tasks: number; last: number; trusted: boolean }
export type AutopilotState = { apps: AutopilotApp[]; scanned: number; next: number; folders?: string[] }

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
