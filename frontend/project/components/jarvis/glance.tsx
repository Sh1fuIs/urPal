import { Cloud, CloudFog, CloudLightning, CloudMoon, CloudSun, Moon, Snowflake, Sparkles, Sun, Zap } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { library, type Battery, type Glance, type Quota, type Weather } from '@/lib/jarvis/library'
import { cn } from '@/lib/utils'

/** What the closed island cycles through while idle: weather, battery and Gemini quota. */
export type GlanceItem =
  | { kind: 'weather'; weather: Weather }
  | { kind: 'battery'; battery: Battery }
  | { kind: 'quota'; quota: Quota }

const REFRESH_MS = 60_000

export function useGlance(refreshKey: unknown): GlanceItem[] {
  const [glance, setGlance] = useState<Glance | null>(null)
  useEffect(() => {
    let alive = true
    const load = () => library<Glance>('glance').then(data => { if (alive) setGlance(data) }).catch(() => {})
    load()
    const timer = window.setInterval(load, REFRESH_MS)
    return () => { alive = false; window.clearInterval(timer) }
  }, [refreshKey])

  if (!glance) return []
  const items: GlanceItem[] = []
  if (glance.weather) items.push({ kind: 'weather', weather: glance.weather })
  if (glance.battery) items.push({ kind: 'battery', battery: glance.battery })
  items.push({ kind: 'quota', quota: glance.quota })
  return items
}

export function GlanceView({ item }: { item: GlanceItem }) {
  if (item.kind === 'weather') {
    const { weather } = item
    return (
      <Row icon={<WeatherIcon weather={weather} />} value={`${weather.temp}°`} detail={weather.text}
        title={weather.place ? `Weather near ${weather.place}` : 'Weather'} />
    )
  }
  if (item.kind === 'battery') {
    const { battery } = item
    const detail = battery.charging ? 'Charging' : battery.plugged ? 'Plugged in' : battery.percent <= 20 ? 'Battery low' : 'Battery'
    return <Row icon={<BatteryIcon battery={battery} />} value={`${battery.percent}%`} detail={detail} title="Battery" />
  }
  const { quota } = item
  const left = Math.max(0, Math.round(100 * (1 - quota.requests / Math.max(1, quota.estimate))))
  return (
    <Row icon={<QuotaRing left={left} />} value={`${left}%`} detail="Gemini left"
      title={`About ${quota.requests} of ~${quota.estimate} free requests used today · resets ${quota.resets}`} />
  )
}

function Row({ icon, value, detail, title }: { icon: ReactNode; value: string; detail: string; title: string }) {
  return (
    <span className="glance flex items-center gap-2.5" title={title}>
      <span className="relative grid h-6 w-7 shrink-0 place-items-center" aria-hidden="true">{icon}</span>
      <span className="font-extrabold tabular-nums">{value}</span>
      <span className="max-w-40 truncate text-sm font-semibold text-white/65">{detail}</span>
    </span>
  )
}

function WeatherIcon({ weather }: { weather: Weather }) {
  const hour = new Date().getHours()
  const night = hour < 6 || hour >= 19
  const icon = 'size-[18px]'
  switch (weather.kind) {
    case 'clear':
      return night
        ? <Moon className={cn(icon, 'animate-[glance-bob_4s_ease-in-out_infinite] text-[#c4b5fd]')} strokeWidth={2.4} />
        : <Sun className={cn(icon, 'animate-[spin_12s_linear_infinite] text-[#facc15]')} strokeWidth={2.4} />
    case 'partly': {
      const Partly = night ? CloudMoon : CloudSun
      return <Partly className={cn(icon, 'animate-[glance-drift_5s_ease-in-out_infinite] text-[#fde68a]')} strokeWidth={2.4} />
    }
    case 'fog':
      return <CloudFog className={cn(icon, 'animate-[glance-drift_7s_ease-in-out_infinite] text-[#cbd5e1]')} strokeWidth={2.4} />
    case 'snow':
      return <Snowflake className={cn(icon, 'animate-[spin_8s_linear_infinite] text-[#e0f2fe]')} strokeWidth={2.4} />
    case 'thunder':
      return <CloudLightning className={cn(icon, 'animate-[glance-flash_4s_linear_infinite] text-[#facc15]')} strokeWidth={2.4} />
    case 'rain':
      return (
        <>
          <Cloud className="absolute top-0 size-4 text-[#cbd5e1]" strokeWidth={2.6} />
          {[0, 1, 2].map(drop => (
            <span key={drop} className="absolute top-3.5 h-[5px] w-[1.5px] rounded-full bg-[#60a5fa] animate-[glance-drop_1s_linear_infinite]"
              style={{ left: 7 + drop * 4, animationDelay: `${drop * 0.33}s` }} />
          ))}
        </>
      )
    default:
      return <Cloud className={cn(icon, 'animate-[glance-drift_6s_ease-in-out_infinite] text-[#cbd5e1]')} strokeWidth={2.4} />
  }
}

function BatteryIcon({ battery }: { battery: Battery }) {
  const color = battery.charging || battery.percent > 50 ? '#6ee7a8' : battery.percent > 20 ? '#facc15' : '#f87171'
  return (
    <span className="relative h-3.5 w-[27px]">
      <span className="absolute inset-y-0 left-0 right-[3px] overflow-hidden rounded-[3px] border-[1.5px] border-white/75 p-px">
        <span className="relative block h-full overflow-hidden rounded-[1px] transition-[width] duration-700"
          style={{ width: `${Math.max(8, battery.percent)}%`, background: color }}>
          {battery.charging && (
            <span className="absolute inset-0 animate-[glance-charge_1.6s_ease-in-out_infinite] bg-gradient-to-r from-transparent via-white/70 to-transparent" />
          )}
        </span>
      </span>
      <span className="absolute top-1/2 right-0 h-[5px] w-[2px] -translate-y-1/2 rounded-r-sm bg-white/75" />
      {battery.charging && (
        <Zap className="absolute top-1/2 left-[7.5px] size-3.5 -translate-y-1/2 animate-[glance-pulse_1.6s_ease-in-out_infinite] fill-white text-black"
          strokeWidth={1.5} />
      )}
      {!battery.charging && battery.percent <= 20 && (
        <span className="absolute inset-0 animate-pulse rounded-[3px] ring-1 ring-[#f87171]/60" />
      )}
    </span>
  )
}

const RING = 2 * Math.PI * 9

/** Gemini requests left today, as a percentage of the day's estimate. */
export function quotaLeft(quota: Quota) {
  return Math.max(0, Math.round(100 * (1 - quota.requests / Math.max(1, quota.estimate))))
}

export function quotaTitle(quota: Quota) {
  return `About ${quota.requests} of ~${quota.estimate} free requests used today · resets ${quota.resets}`
}

/** Low enough to say so before a task starts. */
export const QUOTA_LOW = 15

export function QuotaRing({ left }: { left: number }) {
  const color = left > 30 ? '#a5adff' : left > 10 ? '#facc15' : '#f87171'
  return (
    <>
      <svg viewBox="0 0 22 22" className="size-[22px] -rotate-90">
        <circle cx="11" cy="11" r="9" fill="none" stroke="rgb(255 255 255 / 0.15)" strokeWidth="2.5" />
        <circle cx="11" cy="11" r="9" fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round"
          strokeDasharray={RING} strokeDashoffset={RING * (1 - left / 100)}
          className="animate-[glance-ring_900ms_ease-out] transition-[stroke-dashoffset] duration-700"
          style={{ ['--glance-ring' as string]: `${RING}` }} />
      </svg>
      <Sparkles className="absolute size-2.5 animate-[glance-twinkle_2.4s_ease-in-out_infinite]" style={{ color }} strokeWidth={2.6} />
    </>
  )
}

/** The colour Pal's eyes take while glancing at an item. */
export function glanceColor(item: GlanceItem) {
  if (item.kind === 'weather') return '#ffd166'
  if (item.kind === 'battery') {
    const { battery } = item
    return battery.charging || battery.percent > 50 ? '#6ee7a8' : battery.percent > 20 ? '#facc15' : '#f87171'
  }
  return '#a5adff'
}

/** A glass card on Home: the same weather, battery and Gemini glances, bigger. */
export function GlanceCard({ item }: { item: GlanceItem }) {
  let icon: ReactNode, value: string, detail: string, title: string
  if (item.kind === 'weather') {
    icon = <WeatherIcon weather={item.weather} />
    value = `${item.weather.temp}°`
    detail = item.weather.text
    title = item.weather.place ? `Weather near ${item.weather.place}` : 'Weather'
  } else if (item.kind === 'battery') {
    const { battery } = item
    icon = <BatteryIcon battery={battery} />
    value = `${battery.percent}%`
    detail = battery.charging ? 'Charging' : battery.plugged ? 'Plugged in' : battery.percent <= 20 ? 'Battery low' : 'Battery'
    title = 'Battery'
  } else {
    const { quota } = item
    const left = Math.max(0, Math.round(100 * (1 - quota.requests / Math.max(1, quota.estimate))))
    icon = <QuotaRing left={left} />
    value = `${left}%`
    detail = 'Gemini left today'
    title = `About ${quota.requests} of ~${quota.estimate} free requests used today · resets ${quota.resets}`
  }
  return (
    <div className="glance flex min-w-0 items-center gap-3" title={title}>
      <span className="relative grid h-7 w-8 shrink-0 scale-125 place-items-center" aria-hidden="true">{icon}</span>
      <span className="min-w-0">
        <span className="block text-[22px] leading-none font-semibold tabular-nums">{value}</span>
        <span className="mt-1 block truncate text-[12.5px] font-medium text-white/50">{detail}</span>
      </span>
    </div>
  )
}
