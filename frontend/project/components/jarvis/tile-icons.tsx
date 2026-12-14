import { useId, type ReactNode } from 'react'

/**
 * urPal's app icons: rich, glossy rounded squares drawn in SVG (no image files, nothing fetched).
 * Every icon is a 100×100 drawing; size it with className.
 */

type Paint = { id: string }

function Frame({ from, to, className, children, defs }: { from: string; to: string; className?: string; children: (paint: Paint) => ReactNode; defs?: (paint: Paint) => ReactNode }) {
  const id = useId().replace(/:/g, '')
  const paint = { id }
  return (
    <svg viewBox="0 0 100 100" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={`${id}bg`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={from} />
          <stop offset="1" stopColor={to} />
        </linearGradient>
        <linearGradient id={`${id}gloss`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity=".34" />
          <stop offset=".5" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <clipPath id={`${id}clip`}><rect width="100" height="100" rx="23" /></clipPath>
        <filter id={`${id}shadow`} x="-20%" y="-20%" width="140%" height="150%">
          <feDropShadow dx="0" dy="2.2" stdDeviation="2.2" floodColor="#000" floodOpacity=".32" />
        </filter>
        {defs?.(paint)}
      </defs>
      <g clipPath={`url(#${id}clip)`}>
        <rect width="100" height="100" fill={`url(#${id}bg)`} />
        {children(paint)}
        <rect width="100" height="100" fill={`url(#${id}gloss)`} />
      </g>
      <rect x=".6" y=".6" width="98.8" height="98.8" rx="22.4" fill="none" stroke="#fff" strokeOpacity=".16" strokeWidth="1.2" />
    </svg>
  )
}

const url = (paint: Paint, name: string) => `url(#${paint.id}${name})`

function Vertical({ id, from, to, y1 = 0, y2 = 100 }: { id: string; from: string; to: string; y1?: number; y2?: number }) {
  return (
    <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="0" y1={y1} x2="0" y2={y2}>
      <stop offset="0" stopColor={from} />
      <stop offset="1" stopColor={to} />
    </linearGradient>
  )
}

/** Island & weather: a cloud in front of the sun. */
export function WeatherIcon({ className }: { className?: string }) {
  return (
    <Frame from="#56b3ff" to="#1663e8" className={className} defs={p => (
      <>
        <radialGradient id={`${p.id}sun`} cx=".4" cy=".35" r=".7"><stop offset="0" stopColor="#fff27a" /><stop offset="1" stopColor="#f5b100" /></radialGradient>
        <Vertical id={`${p.id}cloud`} from="#ffffff" to="#d5e3f3" y1={34} y2={78} />
      </>
    )}>
      {p => (
        <>
          <circle cx="65" cy="37" r="15" fill={url(p, 'sun')} />
          <g fill={url(p, 'cloud')} filter={url(p, 'shadow')}>
            <circle cx="35" cy="62" r="12.5" />
            <circle cx="51" cy="51" r="17" />
            <circle cx="67" cy="61" r="13" />
            <rect x="35" y="58" width="32" height="16.5" />
          </g>
        </>
      )}
    </Frame>
  )
}

/** Gemini quota: rising bars. */
export function StatsIcon({ className }: { className?: string }) {
  return (
    <Frame from="#b14dff" to="#5a0fc8" className={className} defs={p => <Vertical id={`${p.id}bar`} from="#ffffff" to="#e7c9ff" y1={22} y2={80} />}>
      {p => (
        <g fill={url(p, 'bar')} filter={url(p, 'shadow')}>
          <rect x="20" y="56" width="11" height="24" rx="5.5" opacity=".78" />
          <rect x="36" y="44" width="11" height="36" rx="5.5" opacity=".86" />
          <rect x="52" y="32" width="11" height="48" rx="5.5" opacity=".93" />
          <rect x="68" y="20" width="11" height="60" rx="5.5" />
        </g>
      )}
    </Frame>
  )
}

/** Task history: a clock face. */
export function ClockIcon({ className }: { className?: string }) {
  const ticks = Array.from({ length: 12 }, (_, i) => i)
  const hand = (angle: number, length: number) => {
    const a = (angle - 90) * Math.PI / 180
    return { x2: 50 + Math.cos(a) * length, y2: 50 + Math.sin(a) * length }
  }
  return (
    <Frame from="#303035" to="#0c0c0e" className={className} defs={p => (
      <radialGradient id={`${p.id}face`} cx=".45" cy=".4" r=".65"><stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor="#dedee6" /></radialGradient>
    )}>
      {p => (
        <>
          <circle cx="50" cy="50" r="35" fill={url(p, 'face')} filter={url(p, 'shadow')} />
          {ticks.map(i => {
            const a = (i * 30 - 90) * Math.PI / 180
            const major = i % 3 === 0
            return <line key={i} x1={50 + Math.cos(a) * (major ? 26 : 28)} y1={50 + Math.sin(a) * (major ? 26 : 28)}
              x2={50 + Math.cos(a) * 31.5} y2={50 + Math.sin(a) * 31.5} stroke="#1d1d22" strokeWidth={major ? 2.6 : 1.4} strokeLinecap="round" />
          })}
          <line x1="50" y1="50" {...hand(305, 16)} stroke="#151518" strokeWidth="3.8" strokeLinecap="round" />
          <line x1="50" y1="50" {...hand(55, 25)} stroke="#151518" strokeWidth="2.8" strokeLinecap="round" />
          <line x1="50" y1="50" {...hand(196, 28)} stroke="#ff8a00" strokeWidth="1.4" strokeLinecap="round" />
          <circle cx="50" cy="50" r="2.6" fill="#ff8a00" />
        </>
      )}
    </Frame>
  )
}

/** Autopilot: a paper plane. */
export function PlaneIcon({ className }: { className?: string }) {
  return (
    <Frame from="#6cf093" to="#11914a" className={className}>
      {p => (
        <g filter={url(p, 'shadow')} strokeLinejoin="round">
          <path d="M79 21 L19 46 L42 55 Z" fill="#ffffff" />
          <path d="M79 21 L42 55 L51 80 Z" fill="#e3ebf1" />
          <path d="M42 55 L51 80 L47 61 Z" fill="#b7c7d3" />
        </g>
      )}
    </Frame>
  )
}

/** Contacts: a person. */
export function PersonIcon({ className }: { className?: string }) {
  return (
    <Frame from="#ffb648" to="#e5600c" className={className} defs={p => <Vertical id={`${p.id}body`} from="#ffffff" to="#ffe2c8" y1={24} y2={82} />}>
      {p => (
        <g fill={url(p, 'body')} filter={url(p, 'shadow')}>
          <circle cx="50" cy="39" r="14" />
          <path d="M23 82 C23 64 35 57 50 57 C65 57 77 64 77 82 Z" />
        </g>
      )}
    </Frame>
  )
}

/** Memory: a note pad. */
export function NotesIcon({ className }: { className?: string }) {
  return (
    <Frame from="#ffffff" to="#e6e6e8" className={className} defs={p => <Vertical id={`${p.id}band`} from="#ffe066" to="#f5bd1f" y1={0} y2={30} />}>
      {p => (
        <>
          <rect width="100" height="30" fill={url(p, 'band')} />
          <line x1="0" y1="30" x2="100" y2="30" stroke="#d9a30d" strokeWidth="1.2" strokeDasharray="1.5 2.5" />
          {[47, 59, 71, 83].map(y => <line key={y} x1="16" y1={y} x2="84" y2={y} stroke="#c9c9ce" strokeWidth="1.8" />)}
        </>
      )}
    </Frame>
  )
}

/** Gemini keys: a gold key. */
export function KeyIcon({ className }: { className?: string }) {
  return (
    <Frame from="#38383f" to="#111114" className={className} defs={p => (
      <linearGradient id={`${p.id}gold`} gradientUnits="userSpaceOnUse" x1="20" y1="30" x2="80" y2="72">
        <stop offset="0" stopColor="#ffe9a3" /><stop offset=".5" stopColor="#f2b52c" /><stop offset="1" stopColor="#b77612" />
      </linearGradient>
    )}>
      {p => (
        <g transform="rotate(-38 50 50)" fill={url(p, 'gold')} filter={url(p, 'shadow')}>
          <path fillRule="evenodd" d="M33 35 a15 15 0 1 1 0 30 a15 15 0 1 1 0 -30 Z M33 44 a6 6 0 1 0 0 12 a6 6 0 1 0 0 -12 Z" />
          <rect x="46" y="46" width="38" height="8" rx="2.5" />
          <rect x="67" y="53" width="6" height="10" rx="1.5" />
          <rect x="76" y="53" width="6" height="13" rx="1.5" />
        </g>
      )}
    </Frame>
  )
}

/** Connected apps: a plug. */
export function PlugIcon({ className }: { className?: string }) {
  return (
    <Frame from="#4ae6d6" to="#0a8597" className={className} defs={p => <Vertical id={`${p.id}plug`} from="#ffffff" to="#d4f4f2" y1={20} y2={84} />}>
      {p => (
        <g filter={url(p, 'shadow')}>
          <g fill={url(p, 'plug')}>
            <rect x="38" y="19" width="7" height="18" rx="3" />
            <rect x="55" y="19" width="7" height="18" rx="3" />
            <path d="M30 35 h40 v10 a20 20 0 0 1 -14 19 v5 h-12 v-5 a20 20 0 0 1 -14 -19 Z" />
          </g>
          <path d="M50 69 v7 q0 8 -12 8" fill="none" stroke="#ffffff" strokeWidth="6" strokeLinecap="round" />
        </g>
      )}
    </Frame>
  )
}

/** Updates: a bell with a badge. */
export function BellIcon({ className }: { className?: string }) {
  return (
    <Frame from="#e8343b" to="#8a0b12" className={className} defs={p => (
      <>
        <Vertical id={`${p.id}bell`} from="#ffffff" to="#ffd3d3" y1={20} y2={80} />
        <radialGradient id={`${p.id}badge`} cx=".4" cy=".35" r=".7"><stop offset="0" stopColor="#ffc2c2" /><stop offset="1" stopColor="#ff5a5a" /></radialGradient>
      </>
    )}>
      {p => (
        <>
          <g fill={url(p, 'bell')} filter={url(p, 'shadow')}>
            <circle cx="48" cy="22" r="4" />
            <path d="M48 24 C33 24 26 35 26 48 V60 L19 70 H77 L70 60 V48 C70 35 63 24 48 24 Z" />
            <path d="M40 74 a8 8 0 0 0 16 0 Z" />
          </g>
          <circle cx="72" cy="28" r="11" fill={url(p, 'badge')} stroke="#c71c24" strokeWidth="2.5" />
        </>
      )}
    </Frame>
  )
}

/** Phone remote: a phone with a signal. */
export function PhoneIcon({ className }: { className?: string }) {
  return (
    <Frame from="#8b93ff" to="#3b3fb8" className={className} defs={p => <Vertical id={`${p.id}phone`} from="#ffffff" to="#dcdfff" y1={16} y2={86} />}>
      {p => (
        <g filter={url(p, 'shadow')}>
          <rect x="31" y="17" width="34" height="66" rx="8" fill={url(p, 'phone')} />
          <rect x="36" y="25" width="24" height="44" rx="3" fill="#4b50d6" />
          <rect x="43" y="74" width="10" height="3" rx="1.5" fill="#4b50d6" />
          <path d="M70 34 q8 8 0 16 M76 28 q14 14 0 28" fill="none" stroke="#ffffff" strokeWidth="4" strokeLinecap="round" />
        </g>
      )}
    </Frame>
  )
}

/** Settings: a gear. */
export function GearIcon({ className }: { className?: string }) {
  return (
    <Frame from="#e2e5ea" to="#9a9ea6" className={className} defs={p => (
      <linearGradient id={`${p.id}steel`} gradientUnits="userSpaceOnUse" x1="0" y1="18" x2="0" y2="82">
        <stop offset="0" stopColor="#70747c" /><stop offset="1" stopColor="#2e3136" />
      </linearGradient>
    )}>
      {p => (
        <g filter={url(p, 'shadow')}>
          <g fill={url(p, 'steel')}>
            {Array.from({ length: 8 }, (_, i) => <rect key={i} x="44" y="17" width="12" height="16" rx="3" transform={`rotate(${i * 45} 50 50)`} />)}
            <circle cx="50" cy="50" r="24" />
          </g>
          <circle cx="50" cy="50" r="13" fill="#c9ccd2" />
          <circle cx="50" cy="50" r="8" fill="#4a4e55" />
        </g>
      )}
    </Frame>
  )
}

/** A website or app urPal has no drawing for: its first letter on a colour made from its name. */
export function LetterIcon({ name, className }: { name: string; className?: string }) {
  let hash = 0
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  const hue = hash % 360
  return (
    <Frame from={`hsl(${hue} 80% 62%)`} to={`hsl(${(hue + 25) % 360} 75% 36%)`} className={className}>
      {p => (
        <text x="50" y="66" textAnchor="middle" fontSize="46" fontWeight="700" fill="#fff" filter={url(p, 'shadow')}
          fontFamily="'Segoe UI Variable Display', 'Segoe UI', system-ui, sans-serif">{(name.replace(/^www\./, '')[0] ?? '?').toUpperCase()}</text>
      )}
    </Frame>
  )
}

/** Apps urPal knows, drawn in their own colours, for the Autopilot page. */
export function AppIcon({ app, className }: { app: string; className?: string }) {
  const key = app.toLowerCase()
  if (key.includes('whatsapp')) {
    return (
      <Frame from="#5ef08a" to="#14a845" className={className}>
        {p => (
          <g filter={url(p, 'shadow')}>
            <path d="M50 20 a29 29 0 0 0 -25 44 l-4 15 l15 -4 a29 29 0 1 0 14 -55 Z" fill="#fff" />
            <path d="M39 35 c-3 2 -4 6 -2 11 c3 8 10 15 18 18 c5 2 9 1 11 -2 l1 -3 l-7 -4 l-3 3 c-5 -2 -9 -6 -11 -11 l3 -3 l-4 -7 Z" fill="#1fb855" />
          </g>
        )}
      </Frame>
    )
  }
  if (key === 'chrome') {
    // A browser window with urPal's tab group, not Chrome's own logo.
    return (
      <Frame from="#7c8bff" to="#4338ca" className={className}>
        {p => (
          <g filter={url(p, 'shadow')}>
            <rect x="18" y="24" width="64" height="52" rx="9" fill="#fff" />
            <rect x="18" y="24" width="64" height="13" rx="6" fill="#dfe2ff" />
            <rect x="24" y="28" width="16" height="6" rx="3" fill="#8b5cf6" />
            <rect x="43" y="28" width="12" height="6" rx="3" fill="#b9bdf5" />
            <path d="M30 50 h40 M30 58 h32 M30 66 h22" stroke="#7c8bff" strokeWidth="4" strokeLinecap="round" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('youtube')) {
    return (
      <Frame from="#ffffff" to="#e9e9ec" className={className}>
        {p => (
          <g filter={url(p, 'shadow')}>
            <rect x="16" y="28" width="68" height="46" rx="14" fill="#ff1f1f" />
            <path d="M44 40 L62 51 L44 62 Z" fill="#fff" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('gmail') || key.includes('mail')) {
    return (
      <Frame from="#ffffff" to="#eceef1" className={className}>
        {p => (
          <g filter={url(p, 'shadow')} strokeLinejoin="round">
            <path d="M18 32 v38 h12 V45 l20 15 l20 -15 v25 h12 V32 l-6 -4 l-26 19 l-26 -19 Z" fill="#ea4335" />
            <path d="M18 32 v38 h12 V45 Z" fill="#4285f4" />
            <path d="M82 32 v38 H70 V45 Z" fill="#34a853" />
            <path d="M70 45 l12 -13 l-6 -4 l-6 4 Z" fill="#fbbc04" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('discord')) {
    return (
      <Frame from="#7984ff" to="#4752e0" className={className}>
        {p => (
          <g filter={url(p, 'shadow')}>
            <path d="M30 32 c7 -4 13 -5 13 -5 l2 4 c3 -1 7 -1 10 0 l2 -4 c0 0 6 1 13 5 c6 10 8 21 7 32 c-6 5 -12 7 -12 7 l-3 -5 c-7 2 -15 2 -22 0 l-3 5 c0 0 -6 -2 -12 -7 c-1 -11 1 -22 5 -32 Z" fill="#fff" />
            <ellipse cx="40" cy="52" rx="5" ry="6" fill="#5865f2" />
            <ellipse cx="60" cy="52" rx="5" ry="6" fill="#5865f2" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('telegram')) {
    return (
      <Frame from="#4cc3ff" to="#1c86d9" className={className}>
        {p => <path d="M20 49 L78 26 L68 76 L50 63 L42 72 L41 58 L69 34 L36 54 Z" fill="#fff" filter={url(p, 'shadow')} strokeLinejoin="round" />}
      </Frame>
    )
  }
  if (key.includes('instagram')) {
    return (
      <Frame from="#8a3ab9" to="#f58529" className={className}>
        {p => (
          <g fill="none" stroke="#fff" strokeWidth="6" filter={url(p, 'shadow')}>
            <rect x="24" y="24" width="52" height="52" rx="15" />
            <circle cx="50" cy="50" r="12" />
            <circle cx="66" cy="34" r="1.5" fill="#fff" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('powershell') || key.includes('terminal') || key.includes('keys')) {
    return (
      <Frame from="#2f5fbf" to="#122c66" className={className}>
        {p => (
          <g stroke="#fff" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" fill="none" filter={url(p, 'shadow')}>
            <path d="M28 34 L46 50 L28 66" />
            <path d="M52 68 H72" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('python')) {
    return (
      <Frame from="#2b2f36" to="#121418" className={className}>
        {p => (
          <g filter={url(p, 'shadow')}>
            <path d="M49 18 c-14 0 -14 6 -14 9 v7 h15 v3 H28 c-7 0 -11 6 -11 14 s4 14 11 14 h6 v-8 c0 -6 5 -11 11 -11 h14 c5 0 9 -4 9 -9 V27 c0 -5 -5 -9 -19 -9 Z" fill="#3e7fd6" />
            <path d="M51 82 c14 0 14 -6 14 -9 v-7 H50 v-3 h22 c7 0 11 -6 11 -14 s-4 -14 -11 -14 h-6 v8 c0 6 -5 11 -11 11 H41 c-5 0 -9 4 -9 9 v10 c0 5 5 9 19 9 Z" fill="#ffd23f" />
            <circle cx="42" cy="26" r="3" fill="#fff" /><circle cx="58" cy="74" r="3" fill="#fff" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('microphone') || key.includes('voice')) {
    return (
      <Frame from="#ffb340" to="#e46a0c" className={className}>
        {p => (
          <g filter={url(p, 'shadow')}>
            <rect x="39" y="18" width="22" height="40" rx="11" fill="#fff" />
            <path d="M29 48 a21 21 0 0 0 42 0" fill="none" stroke="#fff" strokeWidth="6" strokeLinecap="round" />
            <path d="M50 69 v12 M40 81 h20" stroke="#fff" strokeWidth="6" strokeLinecap="round" />
          </g>
        )}
      </Frame>
    )
  }
  if (key.includes('file') || key.includes('explorer') || key.includes('folder')) {
    return (
      <Frame from="#3a8dff" to="#1452c7" className={className} defs={p => <Vertical id={`${p.id}folder`} from="#ffe27a" to="#f3b416" y1={30} y2={78} />}>
        {p => (
          <g filter={url(p, 'shadow')}>
            <path d="M18 32 a5 5 0 0 1 5 -5 h18 l7 7 h29 a5 5 0 0 1 5 5 v36 a5 5 0 0 1 -5 5 H23 a5 5 0 0 1 -5 -5 Z" fill="#d99a0b" />
            <rect x="18" y="40" width="64" height="40" rx="5" fill={url(p, 'folder')} />
          </g>
        )}
      </Frame>
    )
  }
  return <LetterIcon name={app} className={className} />
}

/** The tab bar's small filled glyphs (24×24). */
export function TabGlyph({ name, className }: { name: 'home' | 'history' | 'library' | 'autopilot' | 'settings'; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="currentColor" aria-hidden="true">
      {name === 'home' && <path d="M12 3.2 2.8 11a1 1 0 0 0 1.3 1.5l.9-.8V19a2 2 0 0 0 2 2h3v-5.5a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1V21h3a2 2 0 0 0 2-2v-7.3l.9.8a1 1 0 0 0 1.3-1.5Z" />}
      {/* The tray is drawn almost edge to edge, so it's scaled to 86% about the centre to match the other glyphs' size. */}
      {name === 'history' && <path transform="matrix(0.86 0 0 0.86 1.68 1.68)" d="M5.2 4h13.6a2 2 0 0 1 1.9 1.4l2.2 7V18a2 2 0 0 1-2 2H3.1a2 2 0 0 1-2-2v-5.6l2.2-7A2 2 0 0 1 5.2 4Zm.1 2-1.9 6H8a1 1 0 0 1 1 .8 3 3 0 0 0 6 0 1 1 0 0 1 1-.8h4.6l-1.9-6Z" />}
      {name === 'library' && <path d="M4 3h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm10 0h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM4 13h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1Zm10 0h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-6a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1Z" />}
      {name === 'autopilot' && <path d="M21.4 2.6a1 1 0 0 0-1.1-.2L2.7 9.6a1 1 0 0 0 0 1.9l6.6 2.4 2.4 6.6a1 1 0 0 0 1.9 0l7.2-17.6a1 1 0 0 0-.2-1.1Zm-10 10L7 11l9.6-4.3Z" />}
      {name === 'settings' && <path fillRule="evenodd" d="M10.3 2h3.4l.5 2.6a7.6 7.6 0 0 1 1.9 1.1l2.5-.9 1.7 3-2 1.7a7.7 7.7 0 0 1 0 2.2l2 1.7-1.7 3-2.5-.9a7.6 7.6 0 0 1-1.9 1.1L13.7 22h-3.4l-.5-2.6a7.6 7.6 0 0 1-1.9-1.1l-2.5.9-1.7-3 2-1.7a7.7 7.7 0 0 1 0-2.2l-2-1.7 1.7-3 2.5.9a7.6 7.6 0 0 1 1.9-1.1ZM12 8.6a3.4 3.4 0 1 0 0 6.8 3.4 3.4 0 0 0 0-6.8Z" />}
    </svg>
  )
}
