'use client'

import { Check, ChevronDown, X } from 'lucide-react'
import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

/* What the main window's pages are made of (app/window/window.css). */

const EASE = 'cubic-bezier(.22,1,.36,1)'
export const calm = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
export const wait = (ms: number) => new Promise<void>(done => window.setTimeout(done, ms))
export const why = (error: unknown) => error instanceof Error ? error.message : 'That didn’t work. Try again.'

/** One thing gliding from one look to another. */
export function glide(element: Element, from: Keyframe, to: Keyframe, duration: number, more: KeyframeAnimationOptions = {}) {
  return element.animate([from, to], { duration: calm() ? 1 : duration, easing: EASE, fill: 'backwards', ...more, ...(calm() ? { delay: 0 } : {}) })
}

/** True while this part is on the page: something that took a while may come back too late. */
export function useAlive() {
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  return alive
}

/** One setting: what it is, what that means, and its control. wide: the control gets its own line; below: more under both. */
export function Row({ title, note, wide, below, children }: { title: string; note?: ReactNode; wide?: boolean; below?: ReactNode; children?: ReactNode }) {
  return (
    <section className="row" data-wide={wide || undefined}>
      <div className="what"><h2>{title}</h2>{note && <p>{note}</p>}</div>
      {children && <div className="how">{children}</div>}
      {below && <div className="below">{below}</div>}
    </section>
  )
}

export function Switch({ on, onChange, name }: { on: boolean; onChange: (on: boolean) => void; name: string }) {
  return <button type="button" role="switch" aria-checked={on} aria-label={name} className="sw" onClick={() => onChange(!on)} />
}

/** One of a few, side by side; what's chosen has a light patch that glides. */
export function Choice<T extends string | number>({ options, value, onChange, name }: { options: [T, string][]; value: T | undefined; onChange: (value: T) => void; name: string }) {
  const box = useRef<HTMLDivElement>(null), patch = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    const place = () => {
      const on = box.current?.querySelector<HTMLElement>('[aria-pressed=true]')
      if (!on?.offsetWidth || !patch.current) return
      const first = !patch.current.style.width
      if (first) patch.current.style.transition = 'none'
      patch.current.style.width = `${on.offsetWidth}px`
      patch.current.style.transform = `translateX(${on.offsetLeft}px)`
      if (first) { void patch.current.offsetWidth; patch.current.style.transition = '' }
    }
    place()
    const watch = new ResizeObserver(place)
    watch.observe(box.current!)
    return () => watch.disconnect()
  }, [value])
  return (
    <div ref={box} className="seg" role="group" aria-label={name}>
      <i ref={patch} />
      {options.map(([id, label]) => <button key={id} type="button" aria-pressed={id === value} onClick={() => onChange(id)}>{label}</button>)}
    </div>
  )
}

/** One of many, in a list that opens. */
export function Menu({ options, value, onChange, name }: { options: [string, string][]; value: string; onChange: (value: string) => void; name: string }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null), list = useRef<HTMLUListElement>(null), id = useId()
  const shut = () => { setOpen(false); box.current?.querySelector('button')?.focus() }
  useEffect(() => {
    if (!open) return
    if (list.current) glide(list.current, { opacity: 0, transform: 'translateY(-6px) scale(.98)' }, { opacity: 1, transform: 'none' }, 200)
    list.current?.querySelector<HTMLElement>('[aria-selected=true]')?.focus()
    const away = (event: PointerEvent) => { if (!box.current?.contains(event.target as Node)) setOpen(false) }
    window.addEventListener('pointerdown', away, true)
    return () => window.removeEventListener('pointerdown', away, true)
  }, [open])
  function keys(event: KeyboardEvent) {
    if (!open) return
    if (event.key === 'Escape') { event.stopPropagation(); return shut() }
    const step = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0
    if (!step) return
    event.preventDefault()
    const all = [...list.current!.querySelectorAll<HTMLElement>('button')]
    all[(all.indexOf(document.activeElement as HTMLElement) + step + all.length) % all.length]?.focus()
  }
  return (
    <div ref={box} className="menu" onKeyDown={keys}>
      <button type="button" className="btn" aria-haspopup="listbox" aria-expanded={open} aria-controls={id} aria-label={name} onClick={() => setOpen(!open)}>
        <span>{options.find(([one]) => one === value)?.[1] ?? ''}</span><ChevronDown aria-hidden="true" size={15} />
      </button>
      {open && (
        <ul ref={list} id={id} role="listbox" aria-label={name}>
          {options.map(([one, label]) => (
            <li key={one}><button type="button" role="option" aria-selected={one === value} onClick={() => { onChange(one); shut() }}>{label}{one === value && <Check aria-hidden="true" size={16} />}</button></li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** A button that says what it's doing, and then for a moment what came of it: whatever `does` answers. */
export function Act({ children, busy, does, name, main }: { children: string; busy?: string; does: () => void | string | Promise<string | void>; name?: string; main?: boolean }) {
  const [says, setSays] = useState<string | null>(null)
  const alive = useAlive(), button = useRef<HTMLButtonElement>(null)
  async function act() {
    if (button.current) button.current.style.minWidth = `${button.current.offsetWidth}px`
    setSays(busy ?? children)
    let came: string | void
    try { came = await does() } catch (error) { came = why(error) }
    if (came && alive.current) { setSays(came); await wait(2200) }
    if (!alive.current) return
    setSays(null)
    if (button.current) button.current.style.minWidth = ''
  }
  return <button ref={button} type="button" className="btn" data-main={main || undefined} aria-label={says ? undefined : name} aria-live="polite" disabled={says !== null} onClick={() => void act()}>{says ?? children}</button>
}

const GONE_MS = 7000

export type Line = { id: string; text: ReactNode; plain: string }
/** Lines that can be taken off. With onBack, one that was just removed stays for a moment to bring it back. */
export function Lines({ lines, none, onRemove, onBack }: { lines: Line[]; none: string; onRemove: (line: Line) => Promise<unknown>; onBack?: (line: Line) => Promise<unknown> }) {
  const [gone, setGone] = useState<{ line: Line; at: number; until: number }[]>([])
  const [error, setError] = useState('')
  const alive = useAlive()
  const forget = (line: Line) => setGone(all => all.filter(one => one.line !== line))
  async function remove(line: Line, at: number) {
    setError('')
    try {
      await onRemove(line)
      if (!alive.current || !onBack) return
      setGone(all => [...all, { line, at, until: Date.now() + GONE_MS }])
      window.setTimeout(() => { if (alive.current) forget(line) }, GONE_MS)
    } catch (problem) { if (alive.current) setError(why(problem)) }
  }
  async function back(line: Line) {
    try { await onBack!(line); forget(line) } catch (problem) { setError(why(problem)) }
  }
  const shown: { line: Line; gone: boolean }[] = lines.map(line => ({ line, gone: false }))
  for (const one of gone) shown.splice(Math.min(one.at, shown.length), 0, { line: one.line, gone: true })
  return (
    <div className="lines">
      {shown.length === 0 && <p>{none}</p>}
      {shown.map(({ line, gone }, at) => (
        <div key={(gone ? 'gone ' : '') + line.id} data-gone={gone || undefined}>
          <span>{line.text}</span>
          {gone ? <button type="button" className="btn" onClick={() => void back(line)}>Undo</button>
            : <button type="button" className="x" title="Remove" aria-label={`Remove: ${line.plain}`} onClick={() => void remove(line, at)}><X aria-hidden="true" size={15} /></button>}
        </div>
      ))}
      {error && <p role="alert">{error}</p>}
    </div>
  )
}

/** One line to write something in, with its button; what came of it is said under it. */
export function Write({ name, placeholder, button, busy, secret, does, onLeave }:
  { name: string; placeholder: string; button: string; busy?: string; secret?: boolean; does: (text: string) => Promise<string | void>; onLeave?: () => void }) {
  const [text, setText] = useState(''), [says, setSays] = useState(''), [working, setWorking] = useState(false)
  const alive = useAlive()
  async function save() {
    if (!text.trim() || working) return
    setWorking(true)
    setSays('')
    try {
      const came = await does(text.trim())
      if (!alive.current) return
      setText('')
      setSays(came || '')
    } catch (error) { if (alive.current) setSays(why(error)) }
    if (alive.current) setWorking(false)
  }
  return (
    <form className="write" onSubmit={event => { event.preventDefault(); void save() }}>
      <div>
        <input className="field" type={secret ? 'password' : 'text'} value={text} onChange={event => setText(event.target.value)} placeholder={placeholder} aria-label={name} autoComplete="off" spellCheck={!secret} maxLength={secret ? 200 : 400} autoFocus={!!onLeave} />
        <button type="submit" className="btn" disabled={!text.trim() || working}>{working ? busy ?? button : button}</button>
        {onLeave && <button type="button" className="btn" onClick={onLeave}>Never mind</button>}
      </div>
      {says && <p role="status">{says}</p>}
    </form>
  )
}

export const State = ({ children, off }: { children: ReactNode; off?: boolean }) => <span className="state" data-off={off || undefined}>{children}</span>
/** A download: the classic bar that fills up. */
export const Filling = ({ part, name }: { part: number; name: string }) =>
  <span className="filling" role="progressbar" aria-label={name} aria-valuenow={Math.round(part)}><i style={{ width: `${part}%` }} /></span>
export const Bar = ({ part }: { part: number }) => <span className="bar" role="img" aria-label={`${part}%`}><i style={{ width: `${part}%` }} /></span>

/** Ctrl, Alt and the key, as they look on a keyboard. */
export const Keys = ({ keys }: { keys: string }) => <span className="keys">{keys.split('+').map(key => <kbd key={key}>{key}</kbd>)}</span>

/** urPal's eyes in a ball of its colours: they look at the pointer, blink, and show how it goes. */
export function Orb({ mood = 'rest' }: { mood?: 'rest' | 'happy' | 'shut' | 'wide' }) {
  const ball = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    let last = 0
    const look = (event: PointerEvent) => {
      const now = performance.now()
      if (now - last < 50 || event.pointerType === 'touch' || !ball.current) return
      last = now
      const at = ball.current.getBoundingClientRect(), x = event.clientX - at.left - at.width / 2, y = event.clientY - at.top - at.height / 2
      const far = Math.hypot(x, y) || 1, much = Math.min(1, far / 120)
      ball.current.style.setProperty('--lx', `${(x / far) * 4.5 * much}px`)
      ball.current.style.setProperty('--ly', `${(y / far) * 3.5 * much}px`)
    }
    window.addEventListener('pointermove', look)
    return () => window.removeEventListener('pointermove', look)
  }, [])
  return <span ref={ball} className="orb" data-mood={mood} aria-hidden="true"><span><i /><i /></span></span>
}
