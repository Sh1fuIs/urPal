import {
  AtSign, Ban, Brain, Check, Gauge, History, Home, KeyRound, LoaderCircle, Mail, MessageCircle, PlaneTakeoff, PlugZap, RotateCcw,
  CloudSun, Send, ShieldCheck, Download, RefreshCw, Search, Smartphone, Trash2, Users, X, FolderCheck, MousePointer2, type LucideIcon } from 'lucide-react'
import { renderSVG } from 'uqr'
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { prefValue, setPrefValue } from '@/lib/jarvis/prefs'
import { library, type Connections as ConnectionsData, type AutopilotApp, type AutopilotState, type PastTask, type Quota, type RemoteInfo, type UpdateInfo, type WorkStyle } from '@/lib/jarvis/library'
import { cn } from '@/lib/utils'
import { AnimatePresence, motion } from 'motion/react'
import { PAL, PalEyes } from './pal-eyes'
import { AppIcon, BellIcon, GearIcon, KeyIcon, NotesIcon, PersonIcon, PhoneIcon, PlaneIcon, PlugIcon, WeatherIcon } from './tile-icons'
import { Wordmark } from './wordmark'
import { InfoTip } from './info-tip'
import { MOVE_ASIDE, QUIET, usePin, usePref } from '@/lib/jarvis/launcher'
import { FULLSCREEN, SUMMON } from '@/lib/jarvis/away'
import { useUpdateNow } from '@/lib/jarvis/update-now'
import { FastLookPicker } from './fast-mode'

export type SettingsPart = 'keys' | 'apps' | 'island' | 'updates' | 'phone' | 'contacts' | 'memory'

const ACCENT = '#a5adff'
const card = 'glass'
const chip = 'rounded-full bg-white/[0.12] px-3.5 py-1 text-[13px] font-bold text-white hover:bg-white/10 disabled:opacity-40'
const field = 'min-w-0 rounded-xl border border-white/10 bg-white/[0.06] px-3 py-2 text-sm font-semibold text-white outline-none placeholder:text-white/40 focus:border-[#a5adff]'

export function QuotaCard({ quota }: { quota: Quota | null }) {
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

function Section({ icon: Icon, color, title, aside, info, children }: { icon: LucideIcon; color: string; title: string; aside?: ReactNode; info?: ReactNode; children: ReactNode }) {
  return (
    <section className={cn(card, 'p-3.5')}>
      <div className="mb-2.5 flex items-center gap-2.5">
        <span className="grid size-8 place-items-center rounded-lg" style={{ background: `${color}26`, color }}><Icon className="size-4" strokeWidth={2.4} aria-hidden="true" /></span>
        <h3 className="flex flex-1 items-center gap-2 text-[15px] font-extrabold">{title}{info && <InfoTip title={title} align="left">{info}</InfoTip>}</h3>
        {aside}
      </div>
      {children}
    </section>
  )
}

function useConnections() {
  const [data, setData] = useState<ConnectionsData | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    library<{ connections: ConnectionsData }>('info').then(d => setData(d.connections)).catch(e => setError(e.message))
  }, [])
  useEffect(load, [load])
  return { data, setData, error, load }
}

const SETTINGS_TILES: { id: SettingsPart; label: string; icon: (props: { className?: string }) => ReactNode }[] = [
  { id: 'keys', label: 'Gemini keys', icon: KeyIcon },
  { id: 'apps', label: 'Apps', icon: PlugIcon },
  { id: 'island', label: 'Island', icon: WeatherIcon },
  { id: 'updates', label: 'Updates', icon: BellIcon },
  { id: 'phone', label: 'Phone', icon: PhoneIcon },
  { id: 'contacts', label: 'Contacts', icon: PersonIcon },
  { id: 'memory', label: 'Memory', icon: NotesIcon },
]

/** The small pill under each settings tile, like Autopilot's ON / Off. */
function tileStatus(part: SettingsPart, data: ConnectionsData): { text: string; tone: 'good' | 'warn' | 'plain' } {
  const count = (n: number, word: string) => ({ text: n ? plural(n, word) : 'None yet', tone: 'plain' as const })
  switch (part) {
    case 'keys': return data.keys.main.set ? { text: data.keys.backup.set ? '2 keys' : 'Ready', tone: 'good' } : { text: 'Add key', tone: 'warn' }
    case 'apps': {
      const ready = data.apps.filter(app => app.ok).length
      return { text: `${ready} of ${data.apps.length} ready`, tone: ready ? 'good' : 'plain' }
    }
    case 'island': return data.settings.weather ? { text: 'ON', tone: 'good' } : { text: 'Off', tone: 'plain' }
    case 'updates': return data.settings.updates ? { text: 'ON', tone: 'good' } : { text: 'Off', tone: 'plain' }
    case 'phone': return !data.remote.available ? { text: 'Soon', tone: 'plain' }
      : data.remote.phones.length ? { text: plural(data.remote.phones.length, 'phone'), tone: 'good' } : { text: 'Off', tone: 'plain' }
    case 'contacts': return count(data.contacts.length, 'contact')
    case 'memory': return count(data.memories.length, 'note')
  }
}

/** Settings, laid out like Autopilot: a summary on top, each setting as an app tile, and the chosen one opening below. */
export function SettingsPage({ onChanged, onCheckup }: { onChanged: () => void; onCheckup: () => void }) {
  const { data, setData, error, load } = useConnections()
  const [open, setOpen] = useState<SettingsPart>('keys')
  if (!data) return <p className="p-4 text-sm font-semibold text-white/70">{error || 'Loading…'}</p>
  const ready = data.apps.filter(app => app.ok).length
  const summary = [data.keys.main.set ? 'Gemini key ready' : 'No Gemini key yet', `${ready} app${ready === 1 ? '' : 's'} ready`,
    plural(data.contacts.length, 'contact'), plural(data.memories.length, 'note')].join(' · ')
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 px-1">
        <GearIcon className="size-11 shrink-0 drop-shadow-[0_6px_10px_rgba(0,0,0,.5)]" />
        <div className="min-w-0 flex-1">
          <p className="text-[16px] font-semibold">{data.keys.main.set ? 'All set up' : 'Add a Gemini key to start'}</p>
          <p className="truncate text-xs font-semibold text-white/65">{summary}</p>
        </div>
      </div>
      <p className="flex items-start gap-1.5 px-1 text-[12.5px] font-medium text-white/50">
        <ShieldCheck className="mt-px size-3.5 shrink-0" style={{ color: GREEN }} aria-hidden="true" />
        {data.remote.phones.length ? 'Everything here stays on this PC. Only your paired phone sees your tasks, end-to-end encrypted.'
          : 'Everything here stays on this PC. Tap a tile to change it.'}
      </p>

      <div className="grid grid-cols-7 justify-items-center pt-2" role="tablist" aria-label="Settings">
        {SETTINGS_TILES.map(tile => {
          const Icon = tile.icon
          const status = tileStatus(tile.id, data)
          const chosen = open === tile.id
          return (
            <div key={tile.id} className="flex w-[88px] flex-col items-center gap-2">
              <button type="button" role="tab" aria-selected={chosen} aria-controls="settings-detail" onClick={() => setOpen(tile.id)}
                aria-label={`${tile.label}: ${status.text}`} className="group rounded-[18px] focus-visible:outline-2 focus-visible:outline-[#a5adff]">
                <span className={cn('block size-[60px] rounded-[15px] drop-shadow-[0_8px_12px_rgba(0,0,0,.55)] transition-transform duration-200 group-hover:scale-105 group-active:scale-95',
                  chosen && 'ring-2 ring-white ring-offset-2 ring-offset-black')}>
                  <Icon className="size-full" />
                </span>
              </button>
              <span className={cn('w-full truncate text-center text-[13.5px] font-medium', chosen ? 'text-white' : 'text-white/80')}>{tile.label}</span>
              <span className={cn('rounded-full px-2 py-0.5 text-[10.5px] font-extrabold',
                status.tone === 'good' ? 'bg-[#6ee7a8]/15 text-[#6ee7a8]' : status.tone === 'warn' ? 'bg-[#ffc46b]/15 text-[#ffc46b]' : 'text-white/45')}>
                {status.text}
              </span>
            </div>
          )
        })}
      </div>

      <AnimatePresence mode="wait" initial={false}>
        <motion.div key={open} id="settings-detail" role="tabpanel"
          initial={{ opacity: 0, y: 10, filter: 'blur(4px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }} exit={{ opacity: 0, y: -6, filter: 'blur(4px)' }}
          transition={{ duration: 0.2, ease: [0.2, 0.8, 0.2, 1] }}>
          <SettingsView part={open} data={data} setData={setData} load={load} onChanged={onChanged} onCheckup={onCheckup} />
        </motion.div>
      </AnimatePresence>
    </div>
  )
}

/** One or more settings sections, each also reachable as its own Library tile. */
export function SettingsParts({ parts, onChanged, onCheckup }: { parts: SettingsPart[]; onChanged: () => void; onCheckup: () => void }) {
  const { data, setData, error, load } = useConnections()
  if (!data) return <p className="p-4 text-sm font-semibold text-white/70">{error || 'Loading…'}</p>
  return (
    <div className="flex flex-col gap-3">
      {parts.map(part => <SettingsView key={part} part={part} data={data} setData={setData} load={load} onChanged={onChanged} onCheckup={onCheckup} />)}
    </div>
  )
}

function SettingsView({ part, data, setData, load, onChanged, onCheckup }: {
  part: SettingsPart; data: ConnectionsData; setData: (data: ConnectionsData) => void; load: () => void; onChanged: () => void; onCheckup: () => void
}) {
  return part === 'keys' ? <KeysSection data={data} onSaved={() => { load(); onChanged() }} onCheckup={onCheckup} />
    : part === 'apps' ? (
      <div className="flex flex-col gap-3">
        <WorkStyleSection style={data.settings.work_style ?? 'auto'} folder={data.settings.folder ?? ''}
          onStyle={style => setData({ ...data, settings: { ...data.settings, work_style: style } })} />
        <AppsSection apps={data.apps} />
      </div>
    )
    : part === 'island' ? (
      <div className="flex flex-col gap-3">
        <IslandSection weather={data.settings.weather}
          onWeather={on => { setData({ ...data, settings: { ...data.settings, weather: on } }); onChanged() }} />
        <FastLookPicker />
      </div>
    )
    : part === 'updates' ? <UpdatesSection enabled={data.settings.updates}
        onEnabled={on => setData({ ...data, settings: { ...data.settings, updates: on } })} />
    : part === 'phone' ? <PhoneSection info={data.remote} onChange={remote => setData({ ...data, remote })} />
    : part === 'contacts' ? <ContactsSection data={data} onChange={contacts => setData({ ...data, contacts })} />
    : <MemoriesSection data={data} onChange={memories => setData({ ...data, memories })} />
}

/** A bit of text to paste somewhere else, with a Copy button. */
function CopyText({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch { /* the text is still there to select */ }
  }
  return (
    <span className="mt-1 flex items-center gap-2">
      <code className="min-w-0 flex-1 select-all break-all rounded-lg bg-white/[0.08] px-2 py-1 text-xs text-white">{text}</code>
      <button type="button" className={chip} onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
    </span>
  )
}

const WORK_STYLES: { id: WorkStyle; label: string; text: string }[] = [
  { id: 'auto', label: 'Auto', text: 'urPal picks for each request: it clicks through apps when you would want to see it, and uses commands for work on many files.' },
  { id: 'hands', label: 'Hands-on', text: 'urPal clicks through apps and File Explorer with its purple cursor, so you see every step.' },
  { id: 'fast', label: 'Fast', text: 'urPal uses commands whenever it can. Quicker, but you see less of what it does.' },
]

function WorkStyleSection({ style, folder, onStyle }: { style: WorkStyle; folder: string; onStyle: (style: WorkStyle) => void }) {
  const [saving, setSaving] = useState(false)
  async function choose(next: WorkStyle) {
    if (next === style) return
    setSaving(true)
    try {
      await library('set_work_style', { style: next })
      onStyle(next)
    } catch { /* the choice stays as it was */ } finally {
      setSaving(false)
    }
  }
  const current = WORK_STYLES.find(option => option.id === style) ?? WORK_STYLES[0]
  return (
    <Section icon={MousePointer2} color="#a5adff" title="How urPal does things"
      info="Hands-on is a little slower than commands, but you watch every move. Commands that change something still ask first.">
      <div role="radiogroup" aria-label="How urPal does things" className="flex gap-1 rounded-full bg-white/10 p-1">
        {WORK_STYLES.map(option => (
          <button key={option.id} type="button" role="radio" aria-checked={style === option.id} disabled={saving}
            onClick={() => void choose(option.id)}
            className={cn('flex-1 rounded-full px-3 py-1.5 text-sm font-bold transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff] disabled:opacity-50',
              style === option.id ? 'bg-[#a5adff] text-[#11132a]' : 'text-white/75 hover:bg-white/10')}>
            {option.label}
          </button>
        ))}
      </div>
      <p className="mt-2 text-xs font-semibold text-white/65">{current.text}</p>
      {folder && (
        <p className="mt-3 border-t border-white/10 pt-3 text-xs font-semibold text-white/65">
          What urPal makes and saves goes in <span className="font-bold break-all text-white/90">{folder}</span>, in
          Received, Made, Downloads and Sorted. Commands that only work in that folder run without asking.
        </p>
      )}
    </Section>
  )
}

function AppsSection({ apps: initial }: { apps: ConnectionsData['apps'] }) {
  const [apps, setApps] = useState(initial)
  const [setup, setSetup] = useState<{ folder?: string; error?: string } | null>(null)
  const chromeReady = apps.find(app => app.id === 'chrome')?.ok ?? false

  // While the Chrome steps are showing, check every few seconds so the tile turns Ready by itself.
  useEffect(() => {
    if (!setup || chromeReady) return
    const timer = setInterval(() => {
      library<{ connections: ConnectionsData }>('info').then(d => setApps(d.connections.apps)).catch(() => {})
    }, 3000)
    return () => clearInterval(timer)
  }, [setup, chromeReady])

  async function connectChrome() {
    try {
      setSetup(await library<{ ok: boolean; folder?: string; error?: string }>('connect_chrome'))
    } catch (e) {
      setSetup({ error: e instanceof Error ? e.message : 'Something went wrong.' })
    }
  }

  return (
    <div className="flex flex-col gap-2.5">
      <div className="grid grid-cols-4 gap-2.5">
        {apps.map(app => (
          <div key={app.id} className={cn(card, 'flex flex-col items-center p-3.5 text-center')}>
            <AppIcon app={app.id} className="size-[52px] drop-shadow-[0_8px_12px_rgba(0,0,0,.55)]" />
            <span className="mt-2 font-extrabold">{app.name}</span>
            <span className={cn('mt-1 rounded-full px-2 py-0.5 text-[10.5px] font-extrabold', app.ok ? 'bg-[#6ee7a8]/15 text-[#6ee7a8]' : 'text-white/45')}>
              {app.ok ? 'Ready' : 'Not ready'}
            </span>
            <p className="mt-1.5 text-xs font-semibold text-white/65">{app.detail}</p>
            {app.id === 'chrome' && !app.ok && (
              <button type="button" className={cn(chip, 'mt-2')} onClick={connectChrome}>Set up</button>
            )}
          </div>
        ))}
      </div>
      {setup && !chromeReady && (
        <div ref={el => el?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })}
          className={cn(card, 'p-3.5 text-[13px] font-semibold text-white/80')}>
          {setup.error || !setup.folder ? <p>{setup.error || 'Something went wrong.'}</p> : (
            <>
              <p className="mb-2 font-extrabold text-white">Connect Chrome</p>
              <ol className="flex list-decimal flex-col gap-2 pl-5">
                <li>
                  In Chrome, open a new tab and go to <CopyText text="chrome://extensions" />
                </li>
                <li>Turn on <b>Developer mode</b> (top right of that page).</li>
                <li>
                  Click <b>Load unpacked</b>, paste this folder into the folder box and click <b>Select Folder</b>:
                  <CopyText text={setup.folder} />
                </li>
                <li>That&apos;s it: the Chrome tile here turns Ready on its own.</li>
              </ol>
              <p className="mt-2 text-xs text-white/55">urPal then works in its own &ldquo;urPal&rdquo; tab group in the background, signed in as you, and leaves your tabs alone. It talks only to urPal on this PC.</p>
            </>
          )}
        </div>
      )}
    </div>
  )
}

/** What the closed island shows while idle. Weather is the only part that goes online, so it can be switched off. */
const SEEN_SWITCHES = 'urpal-seen-hide'

function NewPill() {
  return <span className="rounded-full bg-[#ffd166] px-1.5 py-px text-[10px] font-extrabold tracking-wide text-[#0b0b10] uppercase">New</span>
}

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
  const [moveAside, setMoveAside] = usePref(MOVE_ASIDE)
  const [quiet, setQuiet] = usePref(QUIET, false)
  const [overFull, setOverFull] = usePref(FULLSCREEN, true)
  const [summon, setSummon] = usePref(SUMMON, false)
  const [pin, setPin] = usePin()
  // "New" beside the switches added in 0.9.5, until this page has been seen once.
  const [fresh] = useState(() => prefValue(SEEN_SWITCHES) !== '1')
  useEffect(() => () => setPrefValue(SEEN_SWITCHES, '1'), [])
  return (
    <Section icon={CloudSun} color="#facc15" title="On the island"
      info="What the closed island shows while idle, and where it sits. Weather is the only part that goes online.">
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
      <div className="mt-3 flex items-center gap-3 border-t border-white/10 pt-3">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm font-bold">
            Quiet island
            <InfoTip title="Quiet island" align="left">
              While idle, the closed island shows only Pal&apos;s eyes instead of cycling through weather, battery and Gemini quota.
              Hover over it to see them. Task progress, finished tasks and questions that need you still show as usual.
            </InfoTip>
          </p>
        </div>
        <button type="button" role="switch" aria-checked={quiet} aria-label="Quiet island" onClick={() => setQuiet(!quiet)}
          className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff]',
            quiet ? 'bg-[#a5adff]' : 'bg-white/20')}>
          <span className={cn('absolute top-0.5 left-0 size-5 rounded-full bg-white transition-transform', quiet ? 'translate-x-5.5' : 'translate-x-0.5')} />
        </button>
      </div>
      <div className="mt-3 flex items-center gap-3 border-t border-white/10 pt-3">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm font-bold">Hide over full-screen apps{fresh && <NewPill />}</p>
          <p className="mt-0.5 text-xs font-semibold text-white/65">Out of the way while a game, video or presentation fills the screen. It still shows when something needs you.</p>
        </div>
        <button type="button" role="switch" aria-checked={overFull} aria-label="Hide over full-screen apps" onClick={() => setOverFull(!overFull)}
          className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff]',
            overFull ? 'bg-[#a5adff]' : 'bg-white/20')}>
          <span className={cn('absolute top-0.5 left-0 size-5 rounded-full bg-white transition-transform', overFull ? 'translate-x-5.5' : 'translate-x-0.5')} />
        </button>
      </div>
      <div className="mt-3 flex items-center gap-3 border-t border-white/10 pt-3">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm font-bold">
            Hide until I need it{fresh && <NewPill />}
            <InfoTip title="Hide until I need it" align="left">
              The island stays out of sight while idle. Push the mouse against the top edge of the screen (or the left edge) and it
              comes back; it hides again a moment after the mouse leaves it. It still shows while a task runs and when something needs you.
            </InfoTip>
          </p>
          <p className="mt-0.5 text-xs font-semibold text-white/65">Push the mouse to the top edge of the screen to bring it back.</p>
        </div>
        <button type="button" role="switch" aria-checked={summon} aria-label="Hide until I need it" onClick={() => setSummon(!summon)}
          className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff]',
            summon ? 'bg-[#a5adff]' : 'bg-white/20')}>
          <span className={cn('absolute top-0.5 left-0 size-5 rounded-full bg-white transition-transform', summon ? 'translate-x-5.5' : 'translate-x-0.5')} />
        </button>
      </div>
      <div className="mt-3 flex items-center gap-3 border-t border-white/10 pt-3">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm font-bold">
            Move aside
            <InfoTip title="Move aside" align="left">
              When a window&apos;s tabs or title bar are under the island, it slides to the left side so it never covers them, and
              slides back up when the top is clear. It never moves while open or under your pointer. urPal only reads where windows
              are, never what&apos;s on your screen. You can also drag the island: let go near the left edge or the top and it stays
              there; let go anywhere else and it moves by itself again.
            </InfoTip>
          </p>
          <p className="mt-0.5 text-xs font-semibold text-white/65">
            {pin ? `You pinned it ${pin === 'left' ? 'to the left side' : 'at the top'}. Drag it to the middle of the screen, or switch this on, to let it move by itself.`
              : 'Slide to the left side when a window is under the island.'}
          </p>
        </div>
        {/* Pinned counts as off: switching it on lets the island move by itself again. */}
        <button type="button" role="switch" aria-checked={moveAside && !pin} aria-label="Move aside"
          onClick={() => { if (pin) { setPin(null); setMoveAside(true) } else setMoveAside(!moveAside) }}
          className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff]',
            moveAside && !pin ? 'bg-[#a5adff]' : 'bg-white/20')}>
          <span className={cn('absolute top-0.5 left-0 size-5 rounded-full bg-white transition-transform', moveAside && !pin ? 'translate-x-5.5' : 'translate-x-0.5')} />
        </button>
      </div>
    </Section>
  )
}

/** Which version this is, whether a newer one is out, and the switch for the check at launch. */
function UpdatesSection({ enabled, onEnabled }: { enabled: boolean; onEnabled: (on: boolean) => void }) {
  const [info, setInfo] = useState<UpdateInfo | null>(null)
  const [busy, setBusy] = useState(false)
  const updater = useUpdateNow()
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
      info="At launch, urPal asks GitHub whether a newer version is out and shows a note under the island. It never installs anything by itself."
      aside={<button type="button" className={chip} disabled={busy} onClick={() => void checkNow()}>
        <RefreshCw className={cn('mr-1 inline size-3.5', busy && 'animate-spin')} aria-hidden="true" />Check now</button>}>
      <div className="flex items-center gap-3">
        <p className="flex-1 text-sm font-bold">
          Version {info?.current ?? '…'}
          <span className={cn('ml-2 text-xs font-bold', info?.newer ? 'text-[#ffc46b]' : info?.latest ? 'text-[#6ee7a8]' : 'text-white/60')}>{state}</span>
        </p>
        {info?.newer && (
          <button type="button" className={chip} disabled={updater.state === 'working' || updater.state === 'started'} onClick={() => void updater.start()}>
            Update now</button>
        )}
      </div>
      {updater.message && (
        <p className={cn('mt-1 text-xs font-semibold', updater.state === 'error' ? 'text-[#ff8a8a]' : 'text-white/65')}>
          {updater.message}{updater.state === 'error' && <> <button type="button" className="underline" onClick={() => void library('open_releases').catch(() => {})}>Download from GitHub</button></>}
        </p>
      )}
      <div className="mt-2 flex items-center gap-3">
        <p className="flex-1 text-xs font-semibold text-white/65">
          Check GitHub for a new version when <Wordmark /> starts. It only asks which version is newest; nothing is
          downloaded or installed until you press Update now.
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

/** The phone remote: pair a phone by QR code, see paired phones, and the screenshot switch (off by default). */
function PhoneSection({ info, onChange }: { info: RemoteInfo; onChange: (info: RemoteInfo) => void }) {
  const [pairing, setPairing] = useState<{ url: string; until: number } | null>(null)
  const [error, setError] = useState('')
  const [justPaired, setJustPaired] = useState('')
  const [now, setNow] = useState(() => Date.now())
  const known = info.phones.map(phone => phone.id).join()

  // Online dots stay current, and a phone that scans the code shows up here by itself.
  useEffect(() => {
    let live = true
    const timer = setInterval(() => {
      setNow(Date.now())
      library<RemoteInfo>('remote_info').then(next => {
        if (!live) return
        const added = next.phones.find(phone => !known.split(',').includes(phone.id))
        if (added && pairing) { setPairing(null); setJustPaired(added.name) }
        if (pairing && !next.pairing && !added) setPairing(null)
        onChange(next)
      }).catch(() => {})
    }, 1500)
    return () => { live = false; clearInterval(timer) }
  }, [known, pairing, onChange])

  // Leaving this page takes the code away: it only works while you can see it.
  useEffect(() => () => { void library('remote_cancel').catch(() => {}) }, [])

  async function start() {
    setError('')
    setJustPaired('')
    try {
      const result = await library<{ url: string; expires: number }>('remote_pair')
      setPairing({ url: result.url, until: Date.now() + result.expires * 1000 })
    } catch (e) { setError(e instanceof Error ? e.message : String(e)) }
  }
  async function cancel() {
    setPairing(null)
    onChange(await library<RemoteInfo>('remote_cancel').catch(() => info))
  }
  async function remove(id: string) {
    onChange(await library<RemoteInfo>('remote_remove', { id }).catch(() => info))
  }
  async function screenshots() {
    onChange(await library<RemoteInfo>('remote_screenshots', { on: !info.screenshots }).catch(() => info))
  }
  const left = pairing ? Math.max(0, Math.round((pairing.until - now) / 1000)) : 0

  return (
    <Section icon={Smartphone} color={ACCENT} title="Phone"
      info="Use urPal from your phone, from anywhere: send tasks, follow them live and approve or deny steps. Your phone and this PC share a key from the QR code, and everything between them is end-to-end encrypted. urPal's relay passes the messages along but can't read them."
      aside={info.available && !pairing ? <button type="button" className={chip} onClick={() => void start()}>Connect a phone</button> : undefined}>
      {!info.available ? (
        <p className="text-xs font-semibold text-white/65">The phone remote is coming in a later version of <Wordmark />.</p>
      ) : pairing ? (
        <div className="flex items-center gap-4">
          <div className="size-[150px] shrink-0 rounded-xl bg-white p-2 [&_svg]:size-full" role="img" aria-label="QR code to pair your phone"
            dangerouslySetInnerHTML={{ __html: renderSVG(pairing.url, { ecc: 'M', pixelSize: 6 }) }} />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-bold">Scan this with your phone&apos;s camera</p>
            <p className="mt-1 text-xs font-semibold text-white/65">
              It opens urPal&apos;s phone page, already paired. On iPhone, tap Share → Add to Home Screen to keep it like an app.
            </p>
            <p className="mt-2 flex items-center gap-1.5 text-xs font-bold text-[#a5adff]">
              <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
              {left ? `Waiting for your phone · ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : 'This code expired'}
            </p>
            <div className="mt-2 flex gap-2">
              {!left && <button type="button" className={chip} onClick={() => void start()}>New code</button>}
              <button type="button" className={chip} onClick={() => void cancel()}>Cancel</button>
            </div>
          </div>
        </div>
      ) : (
        <>
          {justPaired && <p className="mb-2 flex items-center gap-1.5 text-xs font-bold text-[#6ee7a8]"><Check className="size-3.5" aria-hidden="true" />Paired with {justPaired}</p>}
          {info.phones.length ? (
            <ul className="flex flex-col gap-1.5">
              {info.phones.map(phone => (
                <li key={phone.id} className="flex items-center gap-2.5 rounded-xl bg-white/[0.05] px-3 py-2">
                  <span className={cn('size-2 shrink-0 rounded-full', phone.online ? 'bg-[#6ee7a8] shadow-[0_0_6px_#6ee7a8]' : 'bg-white/30')} aria-hidden="true" />
                  <span className="min-w-0 flex-1 truncate text-sm font-bold">{phone.name}</span>
                  <span className="text-[11px] font-semibold text-white/50">{phone.online ? 'Open now' : 'Paired'}</span>
                  <button type="button" className="rounded-full p-1 text-white/60 hover:bg-white/10 hover:text-white" aria-label={`Remove ${phone.name}`}
                    onClick={() => void remove(phone.id)}><X className="size-3.5" aria-hidden="true" /></button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs font-semibold text-white/65">
              Send tasks from your phone, follow them live and approve steps from anywhere. Click Connect a phone and scan the code.
            </p>
          )}
          {error && <p className="mt-2 text-xs font-bold text-[#f87171]">{error}</p>}
        </>
      )}
      {info.available && (
        <div className="mt-3 flex items-center gap-3 border-t border-white/10 pt-3">
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-2 text-sm font-bold">
              Screenshots on approvals
              <InfoTip title="Screenshots on approvals" align="left">
                When urPal asks for your OK, your phone also gets a picture of the window in front, so you can see what you&apos;re
                approving. It&apos;s end-to-end encrypted like everything else, but it leaves this PC, so it&apos;s off until you switch it on.
              </InfoTip>
            </p>
            <p className="mt-0.5 text-xs font-semibold text-white/65">{info.screenshots ? 'Your phone sees the window each approval is about.' : 'Off: your phone gets each step in words only.'}</p>
          </div>
          <button type="button" role="switch" aria-checked={info.screenshots} aria-label="Screenshots on approvals" onClick={() => void screenshots()}
            className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-[#a5adff]',
              info.screenshots ? 'bg-[#a5adff]' : 'bg-white/20')}>
            <span className={cn('absolute top-0.5 left-0 size-5 rounded-full bg-white transition-transform', info.screenshots ? 'translate-x-5.5' : 'translate-x-0.5')} />
          </button>
        </div>
      )}
    </Section>
  )
}

function KeysSection({ data, onSaved, onCheckup }: {
  data: ConnectionsData; onSaved: () => void; onCheckup: () => void
}) {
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
      info="urPal thinks with Google Gemini using your own free key. The backup key takes over when the main one runs out for the day. Key check-up times each model and puts the fastest first."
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
        <div className="mt-1.5 flex items-center gap-3 border-t border-white/10 pt-3">
          <div className="min-w-0 flex-1">
            <p className="font-bold">Key check-up</p>
            <p className="mt-0.5 text-xs font-semibold text-white/65">
              Times every Gemini model on your key with one real-sized step each, and puts the best mix of fast and capable first. Run it
              after adding a new key, or when replies feel slow. It never runs by itself.
            </p>
          </div>
          <button type="button" className={chip} onClick={onCheckup}>Run</button>
        </div>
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
      info="People urPal can message for you, with the number or address to use. Each message waits for your Send click, unless that app is on Autopilot."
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
        <p className="text-sm font-semibold text-white/65">Save people once, in any app, then just say &ldquo;message Sam&rdquo; or &ldquo;email Mom&rdquo;. <Wordmark /> also offers to save people it finds.</p>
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
    <Section icon={Brain} color="#f0abfc" title="Memories"
      info="Things you asked urPal to remember. They are added to every request so answers fit you. Delete any you don't want kept.">
      <p className="mb-2 text-xs font-semibold text-white/60"><Wordmark /> reads these notes before every task.</p>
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

const FINE = '#6ee7a8'
const PROBLEM = '#ffc46b'
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** A task's app icon, with a small badge for how it went. Pal stands in when no app was used (research, chat). */
function TaskIcon({ task }: { task: PastTask }) {
  const [first, second] = task.apps ?? []
  return (
    <span className="relative block size-10 shrink-0">
      {first ? (
        <span className="block size-10 drop-shadow-[0_4px_8px_rgba(0,0,0,.45)]"><AppIcon app={`${first.id} ${first.label}`} className="size-full" /></span>
      ) : (
        <span className="grid size-10 place-items-center rounded-[11px] bg-gradient-to-b from-[#2c3263] to-[#161a38] shadow-[inset_0_1px_0_rgba(255,255,255,.12)]">
          <PalEyes mood={task.failed ? 'sad' : 'rest'} color={task.failed ? PROBLEM : PAL.accent} />
        </span>
      )}
      {second && (
        <span className="absolute -top-1.5 -right-1.5 block size-[18px] rounded-[6px] ring-2 ring-[#15161c]" title={`Also ${second.label}`}>
          <AppIcon app={`${second.id} ${second.label}`} className="size-full" />
        </span>
      )}
      <span className="absolute -right-1 -bottom-1 grid size-[17px] place-items-center rounded-full text-[10px] font-black text-[#0b0f0c] ring-2 ring-[#15161c]"
        style={{ background: task.failed ? PROBLEM : FINE }}>
        {task.failed ? '!' : <Check className="size-2.5" strokeWidth={4} aria-hidden="true" />}
      </span>
    </span>
  )
}

/** Tasks per day for the last week, as small bars: how they went, stacked. */
function WeekBars({ tasks }: { tasks: PastTask[] }) {
  const days = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(); date.setHours(0, 0, 0, 0); date.setDate(date.getDate() - (6 - index))
    const key = date.toDateString()
    const done = tasks.filter(task => task.started && new Date(task.started * 1000).toDateString() === key)
    const problems = done.filter(task => task.failed).length
    return { key, letter: date.toLocaleDateString(undefined, { weekday: 'narrow' }), name: date.toLocaleDateString(undefined, { weekday: 'long' }),
      fine: done.length - problems, problems, today: index === 6 }
  })
  const most = Math.max(1, ...days.map(day => day.fine + day.problems))
  return (
    <div className="flex shrink-0 flex-col items-end">
      <p className="mb-2 text-[11.5px] font-semibold text-white/45">Last 7 days</p>
      <div className="flex items-end gap-2">
        {days.map((day, index) => {
          const total = day.fine + day.problems
          return (
            <div key={day.key} className="flex flex-col items-center gap-1.5" title={`${day.name}: ${plural(total, 'task')}${day.problems ? `, ${day.problems} with a problem` : ''}`}>
              <div className="flex h-[62px] w-[14px] flex-col justify-end overflow-hidden rounded-full bg-white/[0.06]">
                <motion.div className="flex w-full flex-col" initial={{ height: 0 }} animate={{ height: `${(total / most) * 100}%` }}
                  transition={{ type: 'spring', visualDuration: 0.6, bounce: 0.15, delay: 0.05 * index }}>
                  {day.problems > 0 && <span className="w-full" style={{ flex: day.problems, background: PROBLEM }} />}
                  {day.fine > 0 && <span className="w-full" style={{ flex: day.fine, background: day.today ? ACCENT : `${ACCENT}b3` }} />}
                </motion.div>
              </div>
              <span className={cn('text-[11px] font-semibold', day.today ? 'text-white' : 'text-white/40')}>{day.letter}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

/** The top of the page: how many tasks, how they went, the last week and the apps used most. */
function HistorySummary({ tasks }: { tasks: PastTask[] }) {
  const problems = tasks.filter(task => task.failed).length
  const counts = new Map<string, { id: string; label: string; count: number }>()
  for (const task of tasks) {
    for (const app of task.apps ?? []) {
      const seen = counts.get(app.id)
      counts.set(app.id, { ...app, count: (seen?.count ?? 0) + 1 })
    }
  }
  const top = [...counts.values()].sort((a, b) => b.count - a.count).slice(0, 4)
  return (
    <div className="glass flex items-start gap-6 p-4">
      <div className="min-w-0 flex-1">
        <p className="flex items-baseline gap-2">
          <span className="text-[34px] leading-none font-semibold tracking-tight">{tasks.length}</span>
          <span className="text-[15px] font-semibold text-white/70">{tasks.length === 1 ? 'task' : 'tasks'}</span>
        </p>
        <p className="mt-2 flex flex-wrap gap-x-3.5 gap-y-1 text-[12.5px] font-medium text-white/65">
          <span className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: FINE }} />{tasks.length - problems} went fine</span>
          {problems > 0 && <span className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: PROBLEM }} />{problems} had a problem</span>}
        </p>
        {top.length > 0 && (
          <div className="mt-3.5 flex flex-wrap gap-1.5" aria-label="Apps used most">
            {top.map(app => (
              <span key={app.id} className="flex items-center gap-1.5 rounded-full bg-white/[0.07] py-1 pr-2.5 pl-1">
                <AppIcon app={`${app.id} ${app.label}`} className="size-5" />
                <span className="text-[12px] font-semibold">{app.label}</span>
                <span className="text-[12px] font-medium text-white/45">{app.count}</span>
              </span>
            ))}
          </div>
        )}
      </div>
      <WeekBars tasks={tasks} />
    </div>
  )
}

/** One past task: its app, what was asked, what was done, when, and Run again on hover. */
function TaskRow({ task, index, onRunAgain }: { task: PastTask; index: number; onRunAgain: (request: string) => void }) {
  const time = task.started ? new Date(task.started * 1000).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) : ''
  return (
    <motion.li className="group relative flex items-center gap-3.5 px-4 py-3 transition-colors hover:bg-white/[0.045]"
      initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.28, ease: [0.2, 0.8, 0.2, 1], delay: Math.min(index, 8) * 0.03 }}>
      <TaskIcon task={task} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-[14.5px] font-semibold text-white" title={task.request}>{task.request}</p>
        <p className="mt-0.5 flex min-w-0 items-center gap-1.5 text-[12px] font-medium text-white/50" title={task.steps.join(' → ')}>
          {task.autopilot && (
            <span className="flex shrink-0 items-center gap-1 font-semibold" style={{ color: FINE }}><PlaneTakeoff className="size-3" aria-hidden="true" />Autopilot</span>
          )}
          {task.failed && <span className="shrink-0 font-semibold" style={{ color: PROBLEM }}>Had a problem</span>}
          {(task.autopilot || task.failed) && <span className="shrink-0 text-white/25">·</span>}
          <span className="min-w-0 truncate">{task.steps.join('  →  ')}</span>
        </p>
      </div>
      <div className="relative flex h-8 w-[104px] shrink-0 items-center justify-end">
        <span className="text-[12px] font-medium text-white/45 transition-opacity duration-150 group-focus-within:opacity-0 group-hover:opacity-0">{time}</span>
        <button type="button" onClick={() => onRunAgain(task.request)} aria-label={`Run again: ${task.request}`}
          className="absolute right-0 flex items-center gap-1.5 rounded-full bg-white/[0.13] px-3 py-1.5 text-[12px] font-bold text-white opacity-0 transition-[opacity,transform] duration-150 group-hover:opacity-100 hover:bg-white/[0.2] focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-[#a5adff] active:scale-95">
          <RotateCcw className="size-3.5" aria-hidden="true" /> Run again
        </button>
      </div>
    </motion.li>
  )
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

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <label className="glass flex flex-1 items-center gap-2.5 rounded-full px-4 py-2.5 focus-within:shadow-[inset_0_0_0_1px_#a5adff]">
          <Search className="size-4 text-white/55" aria-hidden="true" />
          <input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search your tasks"
            className="min-w-0 flex-1 bg-transparent text-sm font-medium text-white outline-none placeholder:text-white/40" aria-label="Search your tasks" />
          {query && (
            <button type="button" onClick={() => setQuery('')} aria-label="Clear the search" className="grid size-5 place-items-center rounded-full bg-white/15 text-white hover:bg-white/25">
              <X className="size-3" strokeWidth={3} aria-hidden="true" />
            </button>
          )}
        </label>
        {confirming ? (
          <span className="flex items-center gap-1.5">
            <span className="px-1 text-[12.5px] font-semibold text-white/70">Clear everything?</span>
            <button type="button" className={cn(chip, 'bg-rose-500/25 text-rose-100 hover:bg-rose-500/35')} onClick={() => void clear()}>Clear all</button>
            <button type="button" className={chip} onClick={() => setConfirming(false)}>Keep</button>
          </span>
        ) : (
          <button type="button" className={cn(chip, 'flex items-center gap-1.5 py-2')} onClick={() => setConfirming(true)} disabled={!tasks?.length}>
            <Trash2 className="size-3.5" aria-hidden="true" /> Clear
          </button>
        )}
      </div>

      {tasks && tasks.length > 0 && !query && <HistorySummary tasks={tasks} />}
      {query && tasks && tasks.length > 0 && (
        <p className="-mb-1 px-1 text-[12.5px] font-semibold text-white/55">{plural(tasks.length, 'task')} match “{query}”</p>
      )}
      {error && <p className="text-sm font-semibold text-rose-300">{error}</p>}

      {!tasks && !error && (
        <div className="glass flex flex-col divide-y divide-white/[0.06] overflow-hidden" role="status" aria-label="Loading your tasks">
          {[0, 1, 2].map(row => (
            <div key={row} className="flex animate-pulse items-center gap-3.5 px-4 py-3">
              <span className="size-10 rounded-[11px] bg-white/10" />
              <span className="flex flex-1 flex-col gap-2"><span className="h-3 w-1/2 rounded bg-white/10" /><span className="h-2.5 w-1/3 rounded bg-white/[0.07]" /></span>
            </div>
          ))}
        </div>
      )}

      {tasks && tasks.length === 0 && (
        <div className="flex flex-col items-center gap-3 py-10 text-center">
          <span className="grid size-16 place-items-center rounded-[20px] bg-gradient-to-b from-[#2c3263] to-[#161a38] shadow-[inset_0_1px_0_rgba(255,255,255,.12)]">
            <PalEyes mood={query ? 'look-l' : 'rest'} size="lg" />
          </span>
          {query ? (
            <p className="text-[14px] font-semibold text-white/70">No tasks match “{query}”.</p>
          ) : (
            <>
              <p className="text-[16px] font-semibold">No tasks yet</p>
              <p className="max-w-[320px] text-[13px] font-medium text-white/55">Everything <Wordmark /> does for you shows up here, so you can find it or run it again.</p>
            </>
          )}
        </div>
      )}

      {groups.map(([label, items]) => (
        <section key={label} className="flex flex-col gap-2">
          <h3 className="flex items-baseline gap-2 px-1">
            <span className="text-[13.5px] font-semibold text-white/90">{label}</span>
            <span className="text-[12px] font-medium text-white/40">{plural(items.length, 'task')}</span>
          </h3>
          <ul className="glass flex flex-col divide-y divide-white/[0.06] overflow-hidden">
            {items.map((task, index) => <TaskRow key={task.id} task={task} index={index} onRunAgain={onRunAgain} />)}
          </ul>
        </section>
      ))}
    </div>
  )
}

const GREEN = '#6ee7a8'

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

  async function untrustFolder(path: string) {
    setBusy(path)
    setError('')
    try {
      setData(await library<AutopilotState>('autopilot_folder', { path }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy('')
    }
  }

  const apps = data?.apps ?? []
  const trustedFolders = data?.folders ?? []
  const onCount = apps.filter(app => app.trusted).length
  const loading = !data || scanning

  return (
    <div className="flex flex-col gap-3">
      <div className="relative px-1">
        <div className="relative flex items-center gap-3">
          <PlaneIcon className="size-11 shrink-0 drop-shadow-[0_6px_10px_rgba(0,0,0,.5)]" />
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-2 text-[16px] font-semibold">
              {!data ? 'Your apps' : onCount ? `${onCount} app${onCount === 1 ? '' : 's'} on autopilot` : 'Nothing on autopilot yet'}
              <InfoTip title="Autopilot" align="left">
                An app on Autopilot lets urPal work in it without asking you first: no approval cards there. In WhatsApp or Gmail
                that means messages to saved contacts send at once, with no Send card. Commands that download, install, delete or
                change settings still ask, and system folders and key files stay off-limits. Run app scan finds the apps you use
                most from your task history.
              </InfoTip>
            </p>
            <p className="text-xs font-semibold text-white/65">
              {data && !scanning ? `Last scan ${minutes(now - data.scanned)} ago · next in ${minutes(data.next - now)}` : 'Reading your task history…'}
            </p>
          </div>
          <button type="button" className={cn(chip, 'flex items-center gap-1.5')} onClick={() => void load(true)} disabled={loading}>
            <RefreshCw className={cn('size-3.5', scanning && 'animate-spin')} aria-hidden="true" /> Run app scan
          </button>
        </div>
        <p className="relative mt-3 flex items-start gap-1.5 text-[12.5px] font-medium text-white/50">
          <ShieldCheck className="mt-px size-3.5 shrink-0" style={{ color: GREEN }} aria-hidden="true" />
          Tap an app below to put it on Autopilot: <Wordmark /> then works there without approval cards. System folders and key files stay off-limits.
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
        <div className={cn('grid grid-cols-5 justify-items-center gap-y-5 pt-2 transition-[filter,opacity] duration-300', loading && 'pointer-events-none opacity-60 blur-[6px]')} aria-hidden={loading}>
          {(data ? apps : Array<AutopilotApp | null>(5).fill(null)).map((app, index) => {
            if (!app) return (
              <div key={index} className="flex w-[84px] animate-pulse flex-col items-center gap-2">
                <span className="size-[54px] rounded-[15px] bg-white/10" /><span className="h-2.5 w-14 rounded bg-white/10" />
              </div>
            )
            const open = asking === app.id
            return (
              <div key={app.id} className="flex w-[104px] flex-col items-center gap-2">
                <button type="button" onClick={() => setAsking(open ? '' : app.id)} aria-expanded={open}
                  aria-label={`${app.label}: ${app.trusted ? 'on Autopilot' : 'not trusted'}`}
                  title={`${app.kind} · ${app.tasks} task${app.tasks === 1 ? '' : 's'}`}
                  className="group relative rounded-[18px] focus-visible:outline-2 focus-visible:outline-[#a5adff]">
                  <span className={cn('block size-[64px] rounded-[15px] drop-shadow-[0_8px_12px_rgba(0,0,0,.55)] transition-transform group-hover:scale-105 group-active:scale-95',
                    app.trusted && 'ring-2 ring-[#6ee7a8] ring-offset-2 ring-offset-black', open && 'ring-2 ring-white ring-offset-2 ring-offset-black')}>
                    <AppIcon app={app.id + ' ' + app.label} className="size-full" />
                  </span>
                  {app.trusted && (
                    <span className="absolute -top-1.5 -right-1.5 grid size-5 place-items-center rounded-full bg-[#6ee7a8] text-[#08140e] shadow">
                      <PlaneTakeoff className="size-3" strokeWidth={2.6} aria-hidden="true" />
                    </span>
                  )}
                </button>
                <span className="w-full truncate text-center text-[14px] font-medium text-white">{app.label}</span>
                {open ? (
                  <span className="flex flex-col items-center gap-1 animate-in fade-in zoom-in-95 duration-150">
                  <span className="text-[10.5px] font-extrabold" style={{ color: app.trusted ? '#f87171' : '#22c55e' }}>{app.trusted ? 'Stop Autopilot?' : 'Autopilot?'}</span>
                  <span className="flex items-center gap-1.5">
                    <button type="button" onClick={() => setAsking('')} aria-label="Cancel"
                      className="grid size-7 place-items-center rounded-full bg-white/15 text-white hover:bg-white/25">
                      <X className="size-3.5" strokeWidth={2.8} aria-hidden="true" />
                    </button>
                    <button type="button" disabled={busy === app.id} onClick={() => void trust(app.id, !app.trusted)}
                      aria-label={app.trusted ? `Stop trusting ${app.label}` : `Trust ${app.label}`}
                      className={cn('grid size-7 place-items-center rounded-full text-white hover:brightness-110 disabled:opacity-50',
                        app.trusted ? 'bg-[#f87171]' : 'bg-[#22c55e]')}>
                      {app.trusted ? <Ban className="size-3.5" strokeWidth={2.8} aria-hidden="true" /> : <Check className="size-4" strokeWidth={3} aria-hidden="true" />}
                    </button>
                  </span>
                  </span>
                ) : (
                  <span className={cn('rounded-full px-2 py-0.5 text-[10.5px] font-extrabold', app.trusted ? 'bg-[#6ee7a8]/15 text-[#6ee7a8]' : 'text-white/45')}>
                    {app.trusted ? 'ON' : 'Off'}
                  </span>
                )}
              </div>
            )
          })}
        </div>
        {data && !scanning && apps.length === 0 && (
          <p className="text-sm font-semibold text-white/65">No apps yet. Apps show up here once <Wordmark /> has done tasks in them.</p>
        )}
      </div>

      <div className="mt-2 flex flex-col gap-2 px-1">
        <p className="flex items-center gap-2 text-[15px] font-semibold">
          <FolderCheck className="size-4" style={{ color: GREEN }} aria-hidden="true" /> Trusted folders
          <InfoTip title="Trusted folders" align="left">
            Commands that only work inside a trusted folder run without a Run card, like a project folder. Commands that
            delete, download, install or change settings still ask, and so does anything that reaches outside the folder.
            To trust a folder, click its button on a PowerShell or Python card.
          </InfoTip>
        </p>
        {trustedFolders.length === 0 ? (
          <p className="text-[12.5px] font-medium text-white/50">None yet. A command card offers to trust the folder it works in.</p>
        ) : (
          <ul className="flex flex-col gap-1.5">
            {trustedFolders.map(path => (
              <li key={path} className="flex items-center gap-2 rounded-xl bg-white/[0.06] px-3 py-2">
                <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-white/85" title={path}>{path}</span>
                <button type="button" disabled={busy === path} onClick={() => void untrustFolder(path)}
                  className={cn(chip, 'shrink-0')}>Stop trusting</button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
