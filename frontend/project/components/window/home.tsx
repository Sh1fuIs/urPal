'use client'

import { ArrowUp, Mic, Search, Square } from 'lucide-react'
import { Fragment, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { stepsOf } from '@/lib/jarvis/did'
import { postToLauncher } from '@/lib/jarvis/launcher'
import { library, type Done } from '@/lib/jarvis/library'
import { undoing } from '@/lib/jarvis/receipt'
import { glide, Orb, useAlive, why } from './parts'
import { notNow, stateOf, type Shared } from './shared'

const AWAY_MS = 260  // the button shows that it was pressed before the window goes

/** The window makes room first: urPal works in the app that was in front before. */
const away = () => window.setTimeout(() => postToLauncher('window away'), AWAY_MS)

export function Home({ shared }: { shared: Shared }) {
  return <><Ask shared={shared} /><Lately shared={shared} /></>
}

function Ask({ shared }: { shared: Shared }) {
  const { island, keys, draft, setDraft } = shared, { now } = island
  const state = stateOf(now, keys), working = now?.status === 'working'
  const [told, setTold] = useState('')
  const alive = useAlive()
  async function send() {
    const asked = draft.trim()
    if (!asked) return
    setTold('')
    const took = await island.ask(asked)
    if (!alive.current) return
    if (took) setDraft('')
    else setTold(notNow(island.now))
  }
  function enter(event: KeyboardEvent) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    void send()
  }
  return (<>
    <div className="hello">
      <Orb mood={state.mood} />
      <div role="status"><h2>{state.word}</h2><p>{state.note}</p></div>
      {working && !now?.stopping && <button type="button" className="btn" onClick={island.stop}><Square aria-hidden="true" size={11} fill="currentColor" />Stop</button>}
    </div>
    <form className="ask" onSubmit={event => { event.preventDefault(); void send() }}>
      <div>
        <textarea rows={1} value={draft} onChange={event => { setDraft(event.target.value); setTold('') }} onKeyDown={enter} placeholder="What should it do?" aria-label="What should urPal do?" maxLength={4000} />
        <button type="button" data-on={now?.voice || undefined} aria-pressed={!!now?.voice} disabled={!now?.agreed} title={now?.voice ? 'Stop listening' : 'Talk to it'} aria-label={now?.voice ? 'Stop listening' : 'Talk to it'}
          onClick={() => { island.voice(); if (!now?.voice) away() }}><Mic aria-hidden="true" size={17} /></button>
        <button type="submit" data-send title="Send" aria-label="Send" disabled={!draft.trim()}><ArrowUp aria-hidden="true" size={17} strokeWidth={2.4} /></button>
      </div>
      {told && <p role="alert">{told}</p>}
    </form>
  </>)
}

const DAY = 24 * 3600
const midnight = () => new Date().setHours(0, 0, 0, 0) / 1000
function dayOf(when: number) {
  const ago = midnight() - when
  return ago <= 0 ? '' : ago <= DAY ? 'Yesterday' : new Date(when * 1000).toLocaleDateString('en', ago < 6 * DAY ? { weekday: 'long' } : { day: 'numeric', month: 'long' })
}
function timeOf(when: number) {
  const ago = Date.now() / 1000 - when
  return ago < 60 ? 'Just now' : ago < 3600 ? `${Math.floor(ago / 60)} min ago` : new Date(when * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

/** What it did, newest first, by day. Undo is there for what can be taken back, and only for that. */
function Lately({ shared }: { shared: Shared }) {
  const { seen, answers } = shared
  const [query, setQuery] = useState(''), [tasks, setTasks] = useState<Done[] | null>(null), [again, setAgain] = useState(0), [, tick] = useState(0)
  useEffect(() => {
    let live = true
    const timer = window.setTimeout(() => {
      library<{ tasks: Done[] }>('tasks', { query: query.trim() }).then(got => { if (live) setTasks(got.tasks) }).catch(() => { if (live) setTasks(had => had ?? []) })
    }, query ? 140 : 0)
    return () => { live = false; window.clearTimeout(timer) }
  }, [query, seen, answers, again])
  useEffect(() => { const timer = window.setInterval(() => tick(n => n + 1), 30_000); return () => window.clearInterval(timer) }, [])
  return (<>
    <div className="lately">
      <h2>Lately</h2>
      {(tasks?.length || query) ? <label data-wide={query ? '' : undefined}><Search aria-hidden="true" size={15} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Find" aria-label="Find in what it did" spellCheck={false} /></label> : null}
    </div>
    {tasks?.length === 0 && <p className="none">{query ? 'Nothing like that.' : 'Nothing yet. What it did comes here, with an Undo where that’s possible.'}</p>}
    {tasks?.map((task, at) => {
      const day = dayOf(task.when)
      return <Fragment key={task.id}>{day !== (at ? dayOf(tasks[at - 1].when) : '') && <h3 className="day">{day}</h3>}<Task task={task} shared={shared} onUndone={() => setAgain(n => n + 1)} /></Fragment>
    })}
  </>)
}

function Task({ task, shared: { island }, onUndone }: { task: Done; shared: Shared; onUndone: () => void }) {
  const [open, setOpen] = useState(false), [said, setSaid] = useState(''), [busy, setBusy] = useState(false)
  const whole = useRef<HTMLDivElement>(null), alive = useAlive()
  useEffect(() => { if (open && whole.current) glide(whole.current, { opacity: 0, transform: 'translateY(-6px)' }, { opacity: 1, transform: 'none' }, 260) }, [open])
  async function press(does: () => Promise<string | void>) {
    setBusy(true)
    setSaid('')
    let came: string | void
    try { came = await does() } catch (error) { came = why(error) }
    if (!alive.current) return
    setBusy(false)
    setSaid(came || '')
  }
  const undo = () => press(async () => {
    if (task.undo === 'ask') return await island.ask(undoing(task), task.id) ? undefined : notNow(island.now)
    const came = await library<{ ok: boolean; said: string }>('undo_task', { id: task.id })
    if (came.ok) onUndone()
    return came.said
  })
  const again = () => press(async () => await island.ask(task.request) ? undefined : notNow(island.now))
  const { earlier, parts } = open ? stepsOf(task.did) : { earlier: false, parts: [] }
  return (
    <article className="last" data-open={open || undefined}>
      <div>
        <button type="button" className="told" aria-expanded={open} onClick={() => setOpen(!open)}>
          <b>{task.request || 'Something you said'}</b>
          {!open && <span>{task.answer}</span>}
        </button>
        <div className="end">
          {task.undone ? <span>Undone</span> : task.undo ? <button type="button" className="btn" disabled={busy} aria-label={`Undo: ${task.request || task.answer.slice(0, 80)}`} title={task.undo === 'now' ? 'Puts it back at once' : 'urPal takes it back in the app, and you can watch'} onClick={() => void undo()}>Undo</button>
            : task.again && <button type="button" className="btn" data-quiet disabled={busy} onClick={() => void again()}>Again</button>}
          <time dateTime={new Date(task.when * 1000).toISOString()}>{timeOf(task.when)}</time>
        </div>
      </div>
      {said && <p className="said" role="status">{said}</p>}
      {open && (
        <div ref={whole} className="whole">
          <p>{task.answer || 'No answer.'}</p>
          {parts.length > 0 && <h3>{earlier ? 'What it did, the last steps' : 'What it did'}</h3>}
          {parts.map((part, at) => <Fragment key={at}>{part.place && <h4>{part.place}</h4>}<ul>{part.steps.map((step, n) => <li key={n}>{step}</li>)}</ul></Fragment>)}
        </div>
      )}
    </article>
  )
}
