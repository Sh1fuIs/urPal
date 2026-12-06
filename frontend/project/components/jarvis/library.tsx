import {
  AtSign, Brain, Gauge, History, Home, KeyRound, LoaderCircle, Mail, MessageCircle, Mic, PlaneTakeoff, PlugZap, RotateCcw,
  CloudSun, Send, ShieldCheck, Download, RefreshCw, Search, Trash2, Users, type LucideIcon,
} from 'lucide-react'
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { library, type Connections as ConnectionsData, type AutopilotApp, type AutopilotState, type PastTask, type Quota, type UpdateInfo } from '@/lib/jarvis/library'
import { cn } from '@/lib/utils'

export type LibraryTab = 'home' | 'connections' | 'history' | 'autopilot'

const ACCENT = '#a5adff'
const card = 'rounded-2xl border-[1.5px] border-white/12 bg-[#16161f]'
const chip = 'rounded-full border-[1.5px] border-white/15 px-3 py-1 text-[13px] font-bold text-white hover:bg-white/10 disabled:opacity-40'
const field = 'min-w-0 rounded-xl border-[1.5px] border-white/15 bg-black/40 px-3 py-2 text-sm font-semibold text-white outline-none placeholder:text-white/40 focus:border-[#a5adff]'

const TABS: { id: LibraryTab; title: string; subtitle: string; icon: LucideIcon; color: string }[] = [
  { id: 'home', title: 'Home', subtitle: 'Chat with Jarvis', icon: Home, color: '#a5adff' },
  { id: 'connections', title: 'Connections', subtitle: 'Keys, apps, people', icon: PlugZap, color: '#5eead4' },
  { id: 'history', title: 'Task history', subtitle: 'What Jarvis did', icon: History, color: '#ffc46b' },
  { id: 'autopilot', title: 'Autopilot', subtitle: 'Apps you trust', icon: PlaneTakeoff, color: '#6ee7a8' },
]

/** The big tab cards and the Gemini quota card on the library's left side. */
export function LibrarySidebar({ tab, onTab, quota }: { tab: LibraryTab; onTab: (tab: LibraryTab) => void; quota: Quota | null }) {
  return (
    <nav aria-label="Library" className="flex h-full w-[232px] shrink-0 flex-col gap-2.5 border-r border-white/10 bg-[#08080c] p-3">
      {TABS.map(item => {
        const Icon = item.icon
        const active = item.id === tab
        return (
          <button key={item.id} type="button" onClick={() => onTab(item.id)} aria-current={active ? 'page' : undefined}
            className={cn('flex items-center gap-3 rounded-[20px] border-[1.5px] p-3 text-left transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-[#a5adff]',
              active ? 'border-[#a5adff] bg-[#232650]' : 'border-white/12 bg-[#16161f] hover:border-white/25')}>
            <span className="grid size-10 shrink-0 place-items-center rounded-xl" style={{ background: `${item.color}26`, color: item.color }}>
              <Icon className="size-5" strokeWidth={2.4} aria-hidden="true" />
            </span>
            <span className="min-w-0">
              <span className="block text-[16px] font-extrabold text-white">{item.title}</span>
              <span className="block truncate text-xs font-semibold text-white/65">{item.subtitle}</span>
            </span>
          </button>
        )
      })}
      <div className="flex-1" />
      <QuotaCard quota={quota} />
    </nav>
  )
}

function QuotaCard({ quota }: { quota: Quota | null }) {
  const share = quota ? Math.min(100, Math.round((quota.requests / quota.estimate) * 100)) : 0
  const color = share >= 90 ? '#f87171' : share >= 70 ? '#ffc46b' : ACCENT
  return (
    <div className={cn(card, 'p-3')}>
      <div className="flex items-center gap-2">
        <Gauge className="size-4" style={{ color }} aria-hidden="true" />
        <span className="flex-1 text-sm font-extrabold">Gemini today</span>
        <span className="text-sm font-extrabold" style={{ color }}>{quota ? `${share}%` : '…'}</span>
      </div>
      <div className="my-2 h-2 overflow-hidden rounded-full bg-white/10" role="progressbar" aria-valuenow={share} aria-valuemin={0} aria-valuemax={100} aria-label="Gemini free quota used today">
        <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${share}%`, background: color }} />
      </div>
      {quota && (
        <>
          <p className="text-[11px] font-semibold text-white/65">{quota.requests} of ~{quota.estimate} requests · resets {quota.resets}</p>
          {quota.limited.length > 0 && <p className="mt-1 text-[11px] font-semibold text-[#ffc46b]">Limit reached: {quota.limited.map(friendlyModel).join(', ')}</p>}
          <p className="mt-1 text-[11px] font-semibold text-white/65"><KeyRound className="mr-1 inline size-3" aria-hidden="true" />{quota.backup_ready ? 'Backup key ready' : 'No backup key'}</p>
        </>
      )}
    </div>
  )
}

function friendlyModel(model: string) {
  return model.replace('gemini-', '').replace(/-/g, ' ')
}

export function useQuota(refreshKey: unknown) {
  const [quota, setQuota] = useState<Quota | null>(null)
  useEffect(() => {
    let live = true
    library<Quota>('quota').then(q => { if (live) setQuota(q) }).catch(() => {})
    return () => { live = false }
  }, [refreshKey])
  return quota
}

function Section({ icon: Icon, color, title, aside, children }: { icon: LucideIcon; color: string; title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className={cn(card, 'p-3.5')}>
      <div className="mb-2.5 flex items-center gap-2.5">
        <span className="grid size-8 place-items-center rounded-lg" style={{ background: `${color}26`, color }}><Icon className="size-4" strokeWidth={2.4} aria-hidden="true" /></span>
        <h3 className="flex-1 text-[15px] font-extrabold">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  )
}

/** Gemini keys, the apps Jarvis works with, saved contacts and memory notes. */
export function ConnectionsPage({ onChanged }: { onChanged: () => void }) {
  const [data, setData] = useState<ConnectionsData | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    library<{ connections: ConnectionsData }>('info').then(d => setData(d.connections)).catch(e => setError(e.message))
  }, [])
  useEffect(load, [load])
  if (!data) return <p className="p-4 text-sm font-semibold text-white/70">{error || 'Loading…'}</p>
  return (
    <div className="flex flex-col gap-3">
      <KeysSection data={data} onSaved={() => { load(); onChanged() }} />
      <div className="grid grid-cols-3 gap-2.5">
        {data.apps.map(app => {
          const Icon = app.id === 'whatsapp' ? MessageCircle : app.id === 'gmail' ? Mail : Mic
          const color = app.id === 'whatsapp' ? '#4ade80' : app.id === 'gmail' ? '#f87171' : '#ffc46b'
          return (
            <div key={app.id} className={cn(card, 'p-3')}>
              <div className="flex items-center gap-2">
                <span className="grid size-8 place-items-center rounded-lg" style={{ background: `${color}26`, color }}><Icon className="size-4" strokeWidth={2.4} aria-hidden="true" /></span>
                <span className="flex-1 font-extrabold">{app.name}</span>
                <span className={cn('size-2.5 rounded-full', app.ok ? 'bg-[#6ee7a8]' : 'bg-white/25')} aria-label={app.ok ? 'Ready' : 'Not ready'} />
              </div>
              <p className="mt-1.5 text-xs font-semibold text-white/65">{app.detail}</p>
            </div>
          )
        })}
      </div>
      <IslandSection weather={data.settings.weather}
        onWeather={on => { setData({ ...data, settings: { ...data.settings, weather: on } }); onChanged() }} />
      <UpdatesSection enabled={data.settings.updates}
        onEnabled={on => setData({ ...data, settings: { ...data.settings, updates: on } })} />
      <ContactsSection data={data} onChange={contacts => setData({ ...data, contacts })} />
      <MemoriesSection data={data} onChange={memories => setData({ ...data, memories })} />
    </div>
  )
}

/** What the closed island shows while idle. Weather is the only part that goes online, so it can be switched off. */
function IslandSection({ weather, onWeather }: { weather: boolean; onWeather: (on: boolean) => void }) {
  const [saving, setSaving] = useState(false)
  async function toggle() {
    setSaving(true)
    try {
      await library('set_weather', { on: !weather })
      onWeather(!weather)
    } catch { /* the switch stays as it was */ } finally {
      setSaving(false)
    }
  }
  return (
    <Section icon={CloudSun} color="#facc15" title="On the island">
      <div className="flex items-center gap-3">
        <p className="flex-1 text-xs font-semibold text-white/65">
          While idle, the island shows weather, battery and Gemini quota in turn. Battery and quota never leave
          your PC. Weather comes from wttr.in, which sees your internet address (so roughly your city).
        </p>
        <button type="button" role="switch" aria-checked={weather} aria-label="Show weather" disabled={saving} onClick={toggle}
          className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff] disabled:opacity-50',
            weather ? 'bg-[#a5adff]' : 'bg-white/20')}>
          <span className={cn('absolute top-0.5 left-0 size-5 rounded-full bg-white transition-transform', weather ? 'translate-x-5.5' : 'translate-x-0.5')} />
        </button>
      </div>
    </Section>
  )
}

/** Which version this is, whether a newer one is out, and the switch for the check at launch. */
function UpdatesSection({ enabled, onEnabled }: { enabled: boolean; onEnabled: (on: boolean) => void }) {
  const [info, setInfo] = useState<UpdateInfo | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { library<UpdateInfo>('update_check').then(setInfo).catch(() => {}) }, [])
  async function checkNow() {
    setBusy(true)
    try { setInfo(await library<UpdateInfo>('update_check', { force: true })) } catch { /* keep what we had */ } finally { setBusy(false) }
  }
  async function toggle() {
    try {
      await library('set_updates', { on: !enabled })
      onEnabled(!enabled)
    } catch { /* the switch stays as it was */ }
  }
  const state = !info ? 'Checking…'
    : info.newer ? `Version ${info.latest} is available`
      : info.latest ? 'Up to date' : enabled ? "Couldn't check right now" : 'Not checked'
  return (
    <Section icon={Download} color={ACCENT} title="Updates"
      aside={<button type="button" className={chip} disabled={busy} onClick={() => void checkNow()}>
        <RefreshCw className={cn('mr-1 inline size-3.5', busy && 'animate-spin')} aria-hidden="true" />Check now</button>}>
      <div className="flex items-center gap-3">
        <p className="flex-1 text-sm font-bold">
          Version {info?.current ?? '…'}
          <span className={cn('ml-2 text-xs font-bold', info?.newer ? 'text-[#ffc46b]' : info?.latest ? 'text-[#6ee7a8]' : 'text-white/60')}>{state}</span>
        </p>
        {info?.newer && (
          <button type="button" className={chip} onClick={() => void library('open_releases').catch(() => {})}>Download</button>
        )}
      </div>
      <div className="mt-2 flex items-center gap-3">
        <p className="flex-1 text-xs font-semibold text-white/65">
          Check GitHub for a new version when Jarvis starts. It only asks which version is newest; nothing is
          downloaded or installed without you.
        </p>
        <button type="button" role="switch" aria-checked={enabled} aria-label="Check for updates" onClick={() => void toggle()}
          className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff]',
            enabled ? 'bg-[#a5adff]' : 'bg-white/20')}>
          <span className={cn('absolute top-0.5 left-0 size-5 rounded-full bg-white transition-transform', enabled ? 'translate-x-5.5' : 'translate-x-0.5')} />
        </button>
      </div>
    </Section>
  )
}

function KeysSection({ data, onSaved }: { data: ConnectionsData; onSaved: () => void }) {
  const [editing, setEditing] = useState<'main' | 'backup' | null>(null)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [state, setState] = useState('')

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!editing) return
    setBusy(true)
    setNote('Checking the key with Google…')
    try {
      const result = await library<{ message: string }>('set_key', { slot: editing, key: value })
      setNote(result.message)
      setEditing(null)
      setValue('')
      onSaved()
    } catch (e) {
      setNote((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function test() {
    setState('checking')
    try {
      const result = await library<{ state: string }>('test_key', { slot: 'main' })
      setState(result.state)
    } catch {
      setState('offline')
    }
  }

  async function removeBackup() {
    if (!window.confirm('Remove the backup key from this PC?')) return
    await library('set_key', { slot: 'backup', key: '' }).catch(() => {})
    onSaved()
  }

  const stateText: Record<string, string> = { checking: 'Checking…', ok: 'Working', invalid: 'Google rejected it', offline: "Couldn't reach Google", missing: 'Not set' }
  return (
    <Section icon={KeyRound} color={ACCENT} title="Gemini keys"
      aside={<button type="button" className={chip} onClick={() => void test()} disabled={state === 'checking'}>{state ? stateText[state] : 'Test key'}</button>}>
      <div className="flex flex-col gap-2 text-sm font-semibold">
        {(['main', 'backup'] as const).map(slot => {
          const key = data.keys[slot]
          return (
            <div key={slot} className="flex items-center gap-2">
              <span className="w-16 text-white/65">{slot === 'main' ? 'Main' : 'Backup'}</span>
              <span className="flex-1 font-bold">{key.set ? `•••• ${key.ends}` : 'Not set'}</span>
              <button type="button" className={chip} onClick={() => { setEditing(slot); setValue(''); setNote('') }}>{key.set ? 'Change' : 'Add'}</button>
              {slot === 'backup' && key.set && <button type="button" className={chip} aria-label="Remove backup key" onClick={() => void removeBackup()}><Trash2 className="size-3.5" aria-hidden="true" /></button>}
            </div>
          )
        })}
        {editing && (
          <form onSubmit={event => void save(event)} className="mt-1 flex gap-2">
            <input autoFocus type="password" value={value} onChange={event => setValue(event.target.value)} className={cn(field, 'flex-1')}
              placeholder={`Paste your ${editing} Gemini key`} aria-label={`New ${editing} Gemini key`} autoComplete="off" spellCheck={false} />
            <button type="submit" disabled={busy || !value.trim()} className="rounded-full bg-[#a5adff] px-4 text-sm font-extrabold text-[#0d0f26] disabled:opacity-40">{busy ? 'Saving…' : 'Save'}</button>
            <button type="button" className={chip} onClick={() => setEditing(null)}>Cancel</button>
          </form>
        )}
        {note && <p className="text-xs font-semibold text-white/75">{note}</p>}
        <p className="text-xs font-semibold text-white/50">Keys stay on this PC. Only the last four characters are shown.</p>
      </div>
    </Section>
  )
}

const CONTACT_APPS: Record<string, { name: string; color: string; icon: LucideIcon; placeholder: string; field: string }> = {
  whatsapp: { name: 'WhatsApp', color: '#4ade80', icon: MessageCircle, placeholder: '+91 98765 43210', field: 'Phone number' },
  gmail: { name: 'Email', color: '#f87171', icon: Mail, placeholder: 'sam@example.com', field: 'Email address' },
  discord: { name: 'Discord', color: '#a5adff', icon: AtSign, placeholder: 'username', field: 'Username' },
  telegram: { name: 'Telegram', color: '#7dd3fc', icon: Send, placeholder: '@username or +91 98765 43210', field: 'Username or number' },
  instagram: { name: 'Instagram', color: '#f9a8d4', icon: AtSign, placeholder: '@username', field: 'Username' },
}

function contactApp(app: string) {
  return CONTACT_APPS[app] ?? { name: app.replace(/-/g, ' '), color: '#5eead4', icon: Users, placeholder: 'username or chat name', field: 'Username' }
}

function ContactIcon({ app }: { app: string }) {
  const info = contactApp(app)
  const Icon = info.icon
  return <Icon className="size-4 shrink-0" style={{ color: info.color }} aria-label={info.name} />
}

function ContactsSection({ data, onChange }: { data: ConnectionsData; onChange: (contacts: ConnectionsData['contacts']) => void }) {
  const [adding, setAdding] = useState(false)
  const [alias, setAlias] = useState('')
  const [app, setApp] = useState('whatsapp')
  const [address, setAddress] = useState('')
  const [error, setError] = useState('')

  async function add(event: FormEvent) {
    event.preventDefault()
    try {
      const result = await library<{ contacts: ConnectionsData['contacts'] }>('add_contact', { alias, app, address })
      onChange(result.contacts)
      setAlias(''); setAddress(''); setError(''); setAdding(false)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function remove(contact: ConnectionsData['contacts'][number]) {
    const result = await library<{ contacts: ConnectionsData['contacts'] }>('delete_contact', { app: contact.app, alias: contact.alias }).catch(() => null)
    if (result) onChange(result.contacts)
  }

  return (
    <Section icon={Users} color="#5eead4" title="Saved contacts"
      aside={<button type="button" className={chip} onClick={() => setAdding(open => !open)}>{adding ? 'Close' : 'Add contact'}</button>}>
      {adding && (
        <form onSubmit={event => void add(event)} className="mb-2.5 flex flex-wrap gap-2">
          <input value={alias} onChange={event => setAlias(event.target.value)} className={cn(field, 'w-28')} placeholder="Sam" aria-label="Contact name" />
          <select value={app} onChange={event => setApp(event.target.value)} className={field} aria-label="App">
            {Object.entries(CONTACT_APPS).map(([id, info]) => <option key={id} value={id}>{info.name}</option>)}
          </select>
          <input value={address} onChange={event => setAddress(event.target.value)} className={cn(field, 'flex-1')}
            placeholder={contactApp(app).placeholder} aria-label={contactApp(app).field} />
          <button type="submit" disabled={!alias.trim() || !address.trim()} className="rounded-full bg-[#5eead4] px-4 text-sm font-extrabold text-[#06201c] disabled:opacity-40">Save</button>
          {error && <p className="w-full text-xs font-semibold text-rose-300">{error}</p>}
        </form>
      )}
      {data.contacts.length === 0 ? (
        <p className="text-sm font-semibold text-white/65">Save people once, in any app, then just say &ldquo;message Sam&rdquo; or &ldquo;email Mom&rdquo;. Jarvis also offers to save people it finds.</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {data.contacts.map(contact => (
            <li key={`${contact.app}-${contact.alias}`} className="flex items-center gap-2 text-sm font-semibold">
              <ContactIcon app={contact.app} />
              <span className="font-extrabold capitalize">{contact.alias}</span>
              <span className="flex-1 truncate text-white/65">{contact.app === 'whatsapp' ? `+${contact.address}` : contact.address}</span>
              <span className="shrink-0 text-[11px] font-bold text-white/45">{contactApp(contact.app).name}</span>
              <button type="button" onClick={() => void remove(contact)} className="rounded-full p-1.5 text-white/60 hover:bg-white/10 hover:text-white" aria-label={`Delete ${contact.alias}`}><Trash2 className="size-3.5" aria-hidden="true" /></button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

function MemoriesSection({ data, onChange }: { data: ConnectionsData; onChange: (memories: ConnectionsData['memories']) => void }) {
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  async function add(event: FormEvent) {
    event.preventDefault()
    try {
      const result = await library<{ memories: ConnectionsData['memories'] }>('add_memory', { note })
      onChange(result.memories)
      setNote(''); setError('')
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function remove(id: number) {
    const result = await library<{ memories: ConnectionsData['memories'] }>('delete_memory', { id }).catch(() => null)
    if (result) onChange(result.memories)
  }

  return (
    <Section icon={Brain} color="#f0abfc" title="Memories">
      <p className="mb-2 text-xs font-semibold text-white/60">Jarvis reads these notes before every task.</p>
      {data.memories.length > 0 && (
        <ul className="mb-2.5 flex flex-col gap-1.5">
          {data.memories.map(memory => (
            <li key={memory.id} className="flex items-start gap-2 text-sm font-semibold">
              <span className="flex-1">{memory.note}</span>
              <button type="button" onClick={() => void remove(memory.id)} className="rounded-full p-1.5 text-white/60 hover:bg-white/10 hover:text-white" aria-label="Delete note"><Trash2 className="size-3.5" aria-hidden="true" /></button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={event => void add(event)} className="flex gap-2">
        <input value={note} onChange={event => setNote(event.target.value)} maxLength={400} className={cn(field, 'flex-1')}
          placeholder="I prefer short replies" aria-label="New memory note" />
        <button type="submit" disabled={!note.trim()} className="rounded-full bg-[#f0abfc] px-4 text-sm font-extrabold text-[#2a0b2e] disabled:opacity-40">Save</button>
      </form>
      {error && <p className="mt-1.5 text-xs font-semibold text-rose-300">{error}</p>}
    </Section>
  )
}

function dayLabel(started: number | null) {
  if (!started) return 'Earlier'
  const date = new Date(started * 1000)
  const today = new Date()
  const yesterday = new Date(); yesterday.setDate(today.getDate() - 1)
  if (date.toDateString() === today.toDateString()) return 'Today'
  if (date.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return date.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' })
}

/** Past tasks from this PC, searchable, with Run again. */
export function HistoryPage({ onRunAgain, onClear, refreshKey }: { onRunAgain: (request: string) => void; onClear: () => Promise<void> | void; refreshKey: unknown }) {
  const [tasks, setTasks] = useState<PastTask[] | null>(null)
  const [query, setQuery] = useState('')
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let live = true
    const timer = window.setTimeout(() => {
      library<{ tasks: PastTask[] }>('history', { query }).then(d => { if (live) setTasks(d.tasks) }).catch(e => setError(e.message))
    }, 150)
    return () => { live = false; window.clearTimeout(timer) }
  }, [query, refreshKey])

  async function clear() {
    setConfirming(false)
    await onClear()
    setTasks([])
  }

  const groups: [string, PastTask[]][] = []
  for (const task of tasks ?? []) {
    const label = dayLabel(task.started)
    const last = groups[groups.length - 1]
    if (last && last[0] === label) last[1].push(task)
    else groups.push([label, [task]])
  }
  const issues = (tasks ?? []).filter(task => task.failed).length

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <label className={cn(card, 'flex flex-1 items-center gap-2 rounded-full px-3.5 py-2')}>
          <Search className="size-4 text-white/60" aria-hidden="true" />
          <input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search your tasks"
            className="min-w-0 flex-1 bg-transparent text-sm font-semibold text-white outline-none placeholder:text-white/45" aria-label="Search your tasks" />
        </label>
        {confirming ? (
          <>
            <button type="button" className={cn(chip, 'border-rose-400/60 text-rose-200')} onClick={() => void clear()}>Clear all</button>
            <button type="button" className={chip} onClick={() => setConfirming(false)}>Keep</button>
          </>
        ) : (
          <button type="button" className={chip} onClick={() => setConfirming(true)} disabled={!tasks?.length}>Clear</button>
        )}
      </div>
      {tasks && tasks.length > 0 && !query && (
        <div className="grid grid-cols-3 gap-2.5">
          {[[tasks.length, 'Tasks', ACCENT], [tasks.length - issues, 'Went fine', '#6ee7a8'], [issues, 'Had a problem', '#ffc46b']].map(([value, label, color]) => (
            <div key={label as string} className={cn(card, 'p-3')}>
              <div className="text-2xl font-extrabold" style={{ color: color as string }}>{value}</div>
              <div className="text-xs font-semibold text-white/65">{label}</div>
            </div>
          ))}
        </div>
      )}
      {error && <p className="text-sm font-semibold text-rose-300">{error}</p>}
      {!tasks && !error && <p className="flex items-center gap-2 text-sm font-semibold text-white/70"><LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {tasks && tasks.length === 0 && <p className="text-sm font-semibold text-white/65">{query ? 'No tasks match that.' : 'Tasks Jarvis does show up here.'}</p>}
      {groups.map(([label, items]) => (
        <div key={label} className="flex flex-col gap-2">
          <h3 className="px-1 text-xs font-extrabold tracking-wide text-white/55 uppercase">{label}</h3>
          {items.map(task => (
            <div key={task.id} className={cn(card, 'p-3')}>
              <div className="flex items-start gap-2.5">
                <span className={cn('mt-1.5 size-2.5 shrink-0 rounded-full', task.failed ? 'bg-[#ffc46b]' : 'bg-[#6ee7a8]')} aria-label={task.failed ? 'Had a problem' : 'Went fine'} />
                <div className="min-w-0 flex-1">
                  <p className="line-clamp-2 text-[14px] font-extrabold">
                    {task.autopilot && <span className="mr-1.5 inline-flex -translate-y-px items-center gap-1 rounded-full bg-[#6ee7a8]/15 px-2 py-0.5 align-middle text-[11px] font-extrabold text-[#6ee7a8]"><PlaneTakeoff className="size-3" aria-hidden="true" />Autopilot</span>}
                    {task.request}
                  </p>
                  <p className="mt-0.5 line-clamp-2 text-xs font-semibold text-white/65">{task.steps.join(' · ')}</p>
                </div>
                {task.started && <span className="shrink-0 text-xs font-semibold text-white/55">{new Date(task.started * 1000).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}</span>}
                <button type="button" onClick={() => onRunAgain(task.request)} className="shrink-0 rounded-full p-1.5 text-white/70 hover:bg-white/10 hover:text-white" aria-label={`Run again: ${task.request}`} title="Run again">
                  <RotateCcw className="size-4" aria-hidden="true" />
                </button>
              </div>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

const GREEN = '#6ee7a8'
const APP_COLORS = ['#a5adff', '#5eead4', '#ffc46b', '#f9a8d4', '#93c5fd', '#fca5a5', '#c4b5fd', '#fdba74']

function appColor(id: string) {
  let hash = 0
  for (const ch of id) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0
  return APP_COLORS[hash % APP_COLORS.length]
}

function minutes(seconds: number) {
  const m = Math.max(0, Math.round(seconds / 60))
  return m < 1 ? 'under a minute' : m < 60 ? `${m} min` : `${Math.round(m / 60)} h`
}

/** Apps from task history, one card each. Trusted apps run without approval cards. */
export function AutopilotPage() {
  const [data, setData] = useState<AutopilotState | null>(null)
  const [scanning, setScanning] = useState(false)
  const [asking, setAsking] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [now, setNow] = useState(() => Date.now() / 1000)

  const load = useCallback(async (scan = false) => {
    setError('')
    if (scan) setScanning(true)
    try {
      const [state] = await Promise.all([
        library<AutopilotState>('autopilot', { scan }),
        // Keep the scan screen up long enough to read.
        new Promise(resolve => window.setTimeout(resolve, scan ? 900 : 700)),
      ])
      setData(state)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setScanning(false)
      setNow(Date.now() / 1000)
    }
  }, [])

  useEffect(() => { void load() }, [load])
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 30_000)
    return () => window.clearInterval(timer)
  }, [])
  // The hourly scan: once the next scan is due, asking again makes the backend rescan.
  useEffect(() => {
    if (data && !scanning && now >= data.next) void load()
  }, [data, now, scanning, load])

  async function trust(id: string, on: boolean) {
    setBusy(id)
    setError('')
    try {
      setData(await library<AutopilotState>('autopilot_trust', { id, on }))
      setAsking('')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy('')
    }
  }

  const apps = data?.apps ?? []
  const onCount = apps.filter(app => app.trusted).length
  const loading = !data || scanning

  return (
    <div className="flex flex-col gap-3">
      <div className={cn(card, 'relative overflow-hidden p-3.5')}>
        <div className="pointer-events-none absolute -top-16 -right-10 size-44 rounded-full opacity-25 blur-3xl" style={{ background: GREEN }} />
        <div className="relative flex items-center gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl" style={{ background: `${GREEN}26`, color: GREEN }}>
            <PlaneTakeoff className="size-5" strokeWidth={2.4} aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[15px] font-extrabold">{!data ? 'Your apps' : onCount ? `${onCount} app${onCount === 1 ? '' : 's'} on autopilot` : 'Nothing on autopilot yet'}</p>
            <p className="text-xs font-semibold text-white/65">
              {data && !scanning ? `Last scan ${minutes(now - data.scanned)} ago · next in ${minutes(data.next - now)}` : 'Reading your task history…'}
            </p>
          </div>
          <button type="button" className={cn(chip, 'flex items-center gap-1.5')} onClick={() => void load(true)} disabled={loading}>
            <RefreshCw className={cn('size-3.5', scanning && 'animate-spin')} aria-hidden="true" /> Run app scan
          </button>
        </div>
        <p className="relative mt-2.5 flex items-start gap-1.5 text-xs font-semibold text-white/65">
          <ShieldCheck className="mt-px size-3.5 shrink-0" style={{ color: GREEN }} aria-hidden="true" />
          In a trusted app Jarvis runs your request without approval cards. System folders and your key files stay off-limits.
        </p>
      </div>

      {error && <p className="text-sm font-semibold text-rose-300">{error}</p>}

      <div className="relative">
        {loading && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-2 rounded-2xl bg-[#0b0b10]/40 backdrop-blur-[2px]" role="status">
            <LoaderCircle className="size-6 animate-spin" style={{ color: GREEN }} aria-hidden="true" />
            <p className="text-sm font-extrabold">{data ? 'Scanning your task history…' : 'Loading your apps from your task history…'}</p>
          </div>
        )}
        <div className={cn('grid grid-cols-2 gap-2.5 transition-[filter,opacity] duration-300', loading && 'pointer-events-none opacity-60 blur-[6px]')} aria-hidden={loading}>
          {(data ? apps : Array<AutopilotApp | null>(6).fill(null)).map((app, index) => {
            if (!app) return (
              <div key={index} className={cn(card, 'h-[118px] animate-pulse p-3')}>
                <div className="flex items-center gap-2.5"><span className="size-9 rounded-xl bg-white/10" /><span className="h-3 w-20 rounded bg-white/10" /></div>
                <div className="mt-6 h-7 rounded-full bg-white/[0.06]" />
              </div>
            )
            const color = appColor(app.id)
            const confirm = asking === app.id
            return (
              <div key={app.id} className={cn(card, 'flex flex-col gap-2.5 p-3 transition-colors duration-200', app.trusted && 'border-[#6ee7a8]/70 bg-[#13201b] shadow-[0_0_18px_-6px_#6ee7a8]')}>
                <div className="flex items-center gap-2.5">
                  <span className="grid size-9 shrink-0 place-items-center rounded-xl text-[15px] font-extrabold" style={{ background: `${color}26`, color }}>{app.label.slice(0, 1).toUpperCase()}</span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[14px] font-extrabold">{app.label}</p>
                    <p className="truncate text-[11px] font-semibold text-white/60">{app.kind} · {app.tasks} task{app.tasks === 1 ? '' : 's'}</p>
                  </div>
                  {app.trusted && <span className="flex shrink-0 items-center gap-1 rounded-full bg-[#6ee7a8]/15 px-2 py-0.5 text-[10px] font-extrabold text-[#6ee7a8]"><PlaneTakeoff className="size-3" aria-hidden="true" />On</span>}
                </div>
                {confirm ? (
                  <div className="flex flex-col gap-1.5">
                    <p className="text-[11px] font-semibold text-white/75">Jarvis will act in {app.label} without asking.</p>
                    <div className="flex gap-1.5">
                      <button type="button" disabled={busy === app.id} onClick={() => void trust(app.id, true)}
                        className="flex-1 rounded-full bg-[#6ee7a8] px-3 py-1 text-[13px] font-extrabold text-[#08140e] hover:brightness-110 disabled:opacity-50">Trust it</button>
                      <button type="button" className={chip} onClick={() => setAsking('')}>Cancel</button>
                    </div>
                  </div>
                ) : app.trusted ? (
                  <button type="button" disabled={busy === app.id} onClick={() => void trust(app.id, false)} className={cn(chip, 'w-full')}>Stop trusting</button>
                ) : (
                  <button type="button" onClick={() => setAsking(app.id)}
                    className="w-full rounded-full border-[1.5px] border-[#6ee7a8]/60 px-3 py-1 text-[13px] font-extrabold text-[#6ee7a8] hover:bg-[#6ee7a8]/10">Trust</button>
                )}
              </div>
            )
          })}
        </div>
        {data && !scanning && apps.length === 0 && (
          <p className="text-sm font-semibold text-white/65">No apps yet. Apps show up here once Jarvis has done tasks in them.</p>
        )}
      </div>
    </div>
  )
}
