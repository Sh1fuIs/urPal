import { Check, Eye, EyeOff, Pencil, X } from 'lucide-react'
import { useEffect, useRef, useState, type ComponentType } from 'react'
import { BellIcon, ClockIcon, GearIcon, KeyIcon, NotesIcon, PersonIcon, PlaneIcon, PlugIcon, StatsIcon, WeatherIcon } from './tile-icons'
import { library } from '@/lib/jarvis/library'
import { cn } from '@/lib/utils'

export type TileId = 'history' | 'autopilot' | 'contacts' | 'memory' | 'quota' | 'keys' | 'apps' | 'island' | 'updates' | 'settings'

export const TILES: Record<TileId, { title: string; icon: ComponentType<{ className?: string }> }> = {
  history: { title: 'Task history', icon: ClockIcon },
  autopilot: { title: 'Autopilot', icon: PlaneIcon },
  contacts: { title: 'Contacts', icon: PersonIcon },
  memory: { title: 'Memory', icon: NotesIcon },
  quota: { title: 'Gemini quota', icon: StatsIcon },
  keys: { title: 'Gemini keys', icon: KeyIcon },
  apps: { title: 'Connected apps', icon: PlugIcon },
  island: { title: 'Weather', icon: WeatherIcon },
  updates: { title: 'Updates', icon: BellIcon },
  settings: { title: 'Settings', icon: GearIcon },
}
const ORDER = Object.keys(TILES) as TileId[]

type Layout = { id: TileId; hidden: boolean }[]

/** Saved order first, then any tile the saved layout doesn't know yet (new in this version). */
function complete(saved: { id: string; hidden?: boolean }[]): Layout {
  const known = saved.filter((item): item is { id: TileId; hidden?: boolean } => item.id in TILES)
    .map(item => ({ id: item.id, hidden: item.hidden === true }))
  const seen = new Set(known.map(item => item.id))
  return [...known, ...ORDER.filter(id => !seen.has(id)).map(id => ({ id, hidden: false }))]
}

/** The Library: every page as an app tile. Edit mode reorders tiles by dragging and hides them with the eye. */
export function LibraryGrid({ onOpen }: { onOpen: (id: TileId) => void }) {
  const [layout, setLayout] = useState<Layout>(() => complete([]))
  const [editing, setEditing] = useState(false)
  const [dragging, setDragging] = useState<TileId | null>(null)
  const before = useRef<Layout>(layout)

  useEffect(() => {
    library<{ tiles: { id: string; hidden?: boolean }[] }>('tiles').then(data => setLayout(complete(data.tiles))).catch(() => {})
  }, [])

  function startEditing() {
    before.current = layout
    setEditing(true)
  }

  function finish(save: boolean) {
    setEditing(false)
    setDragging(null)
    if (!save) { setLayout(before.current); return }
    library<{ tiles: { id: string; hidden?: boolean }[] }>('set_tiles', { tiles: layout })
      .then(data => setLayout(complete(data.tiles))).catch(() => {})
  }

  function moveOnto(target: TileId) {
    if (!dragging || dragging === target) return
    setLayout(current => {
      const from = current.findIndex(item => item.id === dragging)
      const to = current.findIndex(item => item.id === target)
      const next = [...current]
      const [moved] = next.splice(from, 1)
      next.splice(to, 0, moved)
      return next
    })
  }

  const shown = editing ? layout : layout.filter(item => !item.hidden)

  return (
    <div className="relative px-8 pt-9 pb-16">
      <div className="grid grid-cols-5 justify-items-center gap-y-6">
        {shown.map(({ id, hidden }) => {
          const tile = TILES[id]
          const Icon = tile.icon
          return (
            <div key={id}
              draggable={editing}
              onDragStart={event => { setDragging(id); event.dataTransfer.effectAllowed = 'move' }}
              onDragEnter={() => moveOnto(id)}
              onDragOver={event => editing && event.preventDefault()}
              onDragEnd={() => setDragging(null)}
              className={cn('relative w-[124px]', editing && 'tile-wiggle cursor-grab', dragging === id && 'opacity-40')}>
              <button type="button" tabIndex={editing ? -1 : 0} onClick={() => { if (!editing) onOpen(id) }}
                className={cn('group flex w-full flex-col items-center gap-3 rounded-2xl p-1 focus-visible:outline-2 focus-visible:outline-[#a5adff]', editing && 'pointer-events-none')}>
                <span className={cn('block size-[78px] drop-shadow-[0_10px_14px_rgba(0,0,0,.55)] transition-[transform,opacity] duration-200',
                  !editing && 'group-hover:scale-105 group-active:scale-95', hidden && 'opacity-35')}>
                  <Icon className="size-full" />
                </span>
                <span className={cn('text-center text-[15px] leading-tight font-medium tracking-[0.01em] text-white [text-shadow:0_1px_3px_rgb(0_0_0/0.9)]', hidden && 'opacity-40')}>{tile.title}</span>
              </button>
              {editing && (
                <button type="button" onClick={() => setLayout(current => current.map(item => item.id === id ? { ...item, hidden: !item.hidden } : item))}
                  aria-label={hidden ? `Show ${tile.title}` : `Hide ${tile.title}`} title={hidden ? 'Show' : 'Hide'}
                  className="absolute -top-1 right-3 grid size-[22px] place-items-center rounded-full bg-black text-white hover:bg-[#2a2e3a]">
                  {hidden ? <EyeOff className="size-3" strokeWidth={2.6} /> : <Eye className="size-3" strokeWidth={2.6} />}
                </button>
              )}
            </div>
          )
        })}
      </div>
      <div className="absolute right-5 bottom-5 flex items-center gap-2">
        {editing ? (
          <>
            <button type="button" onClick={() => finish(false)} aria-label="Cancel editing"
              className="grid size-10 place-items-center rounded-full border border-white/20 bg-white/15 backdrop-blur hover:bg-white/25"><X className="size-4.5" strokeWidth={2.6} /></button>
            <button type="button" onClick={() => finish(true)} aria-label="Done editing"
              className="grid size-10 place-items-center rounded-full bg-[#1d8cff] shadow-[inset_0_1px_0_rgba(255,255,255,.35)] hover:brightness-110"><Check className="size-5" strokeWidth={3} /></button>
          </>
        ) : (
          <button type="button" onClick={startEditing} aria-label="Edit library" title="Edit"
            className="grid size-9 place-items-center rounded-full bg-white/[0.08] text-white/60 hover:bg-white/20 hover:text-white"><Pencil className="size-4" strokeWidth={2.4} /></button>
        )}
      </div>
    </div>
  )
}
