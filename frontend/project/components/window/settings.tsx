'use client'

import { Check, Lock, Minus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { VOICE_KEY } from '@/lib/jarvis/approval-keys'
import { FULLSCREEN, SUMMON } from '@/lib/jarvis/away'
import { CURSORS, postToLauncher, useCursor, useCursorWords, usePref, useReceipt } from '@/lib/jarvis/launcher'
import { mb, progress, type Ear } from '@/lib/jarvis/ear'
import { library } from '@/lib/jarvis/library'
import { FAST_LOOKS, useFastLook } from '@/lib/jarvis/looks'
import { useFromLauncher, useLevel } from '@/lib/jarvis/pages'
import { setPrefValue } from '@/lib/jarvis/prefs'
import { WAKE } from '@/lib/jarvis/wake'
import { Choice, Filling, glide, Keys, Lines, Menu, Row, State, Switch, useAlive, why, Write } from './parts'
import { Ring } from './ring'
import type { Shared } from './shared'

/* ---- voice ---- */

const ALT = 1, CTRL = 2, SHIFT = 4  // as Windows counts them (ApprovalKeys.cs)
const REFUSED: Record<string, string> = {
  taken: 'Another app uses those keys already. Try others.',
  letter: 'On a keyboard of this PC those keys type a letter. Try others.',
  no: 'Take Ctrl or Alt together with a letter, a number, Space or an F key.',
}

/** The keys that turn listening on. Pressed here, they're tried at once: what another app has isn't taken. */
function Shortcut({ keys, onSaid }: { keys: string; onSaid: (text: string) => void }) {
  const [asking, setAsking] = useState(false)
  const tried = useRef<string | null>(null)
  useFromLauncher((what, value) => {
    if (what !== 'voice' || tried.current === null) return
    if (REFUSED[value]) onSaid(REFUSED[value])
    else if (value) setPrefValue(VOICE_KEY, tried.current || null)
    tried.current = null
  })
  const attempt = (chosen: string) => {
    tried.current = chosen
    onSaid('')
    setAsking(false)
    postToLauncher(`keys approval voice ${chosen || 'usual'}`)
  }
  useEffect(() => {
    if (!asking) return
    postToLauncher('keys wanted on')  // the ones it has now count as an answer too, instead of turning listening on
    const press = (event: KeyboardEvent) => {
      event.preventDefault()
      event.stopPropagation()
      if (event.key === 'Escape') return setAsking(false)
      if (['Control', 'Alt', 'AltGraph', 'Shift', 'Meta', 'Process'].includes(event.key)) return
      const held = (event.altKey ? ALT : 0) + (event.ctrlKey ? CTRL : 0) + (event.shiftKey ? SHIFT : 0)
      if (held & (ALT | CTRL)) attempt(`${held}.${event.keyCode}`)
      else onSaid(REFUSED.no)
    }
    const shut = () => setAsking(false)
    window.addEventListener('keydown', press, true)
    window.addEventListener('blur', shut)
    return () => { window.removeEventListener('keydown', press, true); window.removeEventListener('blur', shut); postToLauncher('keys wanted off') }
  }, [asking])
  // Its own keys never reach the page: the launcher says that they were pressed.
  useFromLauncher(what => { if (what === 'voice') setAsking(false) })
  return (<>
    <span className="keys" data-wanted={asking || undefined}>{asking ? <kbd>Press the new keys</kbd> : keys ? <Keys keys={keys} /> : 'None yet'}</span>
    {asking ? <button type="button" className="btn" onClick={() => setAsking(false)}>Cancel</button>
      : <button type="button" className="btn" onClick={() => { onSaid(''); setAsking(true) }}>Change</button>}
    {asking && keys !== 'Ctrl+Alt+M' && <button type="button" className="btn" onClick={() => attempt('')}>The usual ones</button>}
  </>)
}

function Level() {
  const bars = useRef<HTMLSpanElement>(null)
  useLevel(value => bars.current?.childNodes.forEach((bar, at) => {
    (bar as HTMLElement).style.transform = `scaleY(${0.18 + 0.82 * Math.min(1, value) * (1 - Math.abs(at - 5) / 8) * (0.7 + 0.3 * Math.random())})`
  }))
  return <span ref={bars} className="level" aria-hidden="true">{Array.from({ length: 11 }, (_, at) => <i key={at} />)}</span>
}

type Microphones = { list: string[]; chosen: string; usual: string }

/** Who writes down what you say. With the download when Cohere isn't there yet. */
function Writer({ ear: { ear, busy, get, stop, choose }, listening }: { ear: Ear; listening: boolean }) {
  const [changed, setChanged] = useState(false)
  if (!ear?.knows) return null
  const below = ear.state === 'stuck' ? <p role="alert">{ear.message} <button type="button" className="link" onClick={() => postToLauncher('restart')}>Restart Fast urPal</button></p>
      : ear.message ? <p role="alert">{ear.message}</p> : changed && listening && <p>From the next time you turn listening on.</p>
  return <Row title="Who writes down your words" below={below}
    note={busy ? progress(ear) : !ear.there ? 'Gemini alone. With Cohere on your PC, the two catch more of what you say.' : ear.on ? 'Cohere, on your PC, together with Gemini.' : 'Gemini alone.'}>
    {ear.there && !busy ? <Choice name="Who writes down your words" value={ear.on ? 'both' : 'one'} options={[['both', 'Cohere and Gemini'], ['one', 'Gemini only']]} onChange={value => { setChanged(true); choose(value === 'both') }} />
      : busy ? ear.state === 'getting' && <button type="button" className="btn" onClick={stop}>Cancel</button>
        : <button type="button" className="btn" onClick={get}>{`Download · ${mb(ear.size)} MB`}</button>}
  </Row>
}

/** "Hey Pal": its switch, or how to get what it needs first. */
function Called({ shared: { ear: { ear, busy, part, get }, guide, setGuide }, listening }: { shared: Shared; listening: boolean }) {
  const [wakes, setWakes] = usePref(WAKE, false)
  const [fresh, setFresh] = useState<'got' | 'on' | null>(null), got = useRef(false)
  useEffect(() => {
    if (busy) got.current = true
    else if (got.current && ear?.there) { got.current = false; setFresh('got') }
  }, [busy, ear?.there])
  useEffect(() => { if (listening) setFresh(null) }, [listening])
  if (!ear?.knows) return null
  const note = busy || !ear.there ? 'Optional. Turns listening on by voice. It needs Cohere, which listens on your PC.'
    : wakes ? fresh === 'on' && !listening ? <b>Try it: say “Hey Pal”.</b> : 'Your microphone stays on. Only this PC hears it until you say it.'
      : fresh === 'got' ? 'Ready. Turn it on when you like. Your microphone stays on for it.' : 'Turns listening on by voice. Your microphone stays on for it.'
  const ring = guide === 'thing' && <Ring x={14} y={11} />
  return <Row title="Say “Hey Pal”" note={note}>
    {busy ? <div className="coming"><Filling name="Cohere" part={part} /><span>{progress(ear)}</span></div>
      : <span className="ringed" data-guided={guide === 'thing' || undefined}>
        {ear.there ? <Switch name="Say Hey Pal" on={wakes} onChange={on => { setGuide(null); setFresh(on ? 'on' : null); setWakes(on) }} />
          : <button type="button" className="btn" onClick={() => { setGuide(null); get() }}>{`Get Cohere · ${mb(ear.size)} MB`}</button>}
        {ring}
      </span>}
  </Row>
}

export function Voice({ shared }: { shared: Shared }) {
  const { island, keys, seen, ear } = shared
  const [spoken, setSpoken] = usePref('urpal-voice-yes', true)
  const [said, setSaid] = useState(''), [trouble, setTrouble] = useState('')
  const [mics, setMics] = useState<Microphones | null>(null)
  useEffect(() => { library<Microphones>('microphones').then(setMics).catch(() => {}) }, [seen])
  const listening = !!island.now?.voice
  const choose = (name: string) => void library<Microphones>('set_microphone', { name }).then(got => { setMics(got); setTrouble(listening ? 'It uses this one from the next time you turn listening on.' : '') }).catch(error => setTrouble(why(error)))
  const names = mics ? [...new Set(mics.chosen ? [...mics.list, mics.chosen] : mics.list)] : []
  return (<>
    <Row title="Talk to it" note="Turns listening on and off, from any app." below={said && <p role="alert">{said}</p>}><Shortcut keys={keys} onSaid={setSaid} /></Row>
    <Called shared={shared} listening={listening} />
    <Row title="Microphone" note={!mics?.list.length ? mics ? 'No microphone found. Plug one in, or turn it on in Windows.' : 'The one it listens to.' : `It listens to ${mics.list.includes(mics.chosen) ? mics.chosen : mics.usual}.`} below={trouble && <p role="status">{trouble}</p>}>
      {listening && <Level />}
      {names.length > 0 && <Menu name="Microphone" value={mics!.chosen} onChange={choose}
        options={[['', 'The one Windows uses'], ...names.map((name): [string, string] => [name, mics!.list.includes(name) ? name : `${name} (not there now)`])]} />}
    </Row>
    <Writer ear={ear} listening={listening} />
    <Row title="Say yes by voice" note={spoken ? 'For simple cards and sending. Paying and deleting need your click.' : 'Every card needs your click. You can still say no.'}><Switch name="Say yes by voice" on={spoken} onChange={setSpoken} /></Row>
  </>)
}

/* ---- tasks ---- */

const folder = (path: string) => path.split(/[\\/]/).filter(Boolean)

export function Tasks({ shared: { info, reload, seen } }: { shared: Shared }) {
  const [folders, setFolders] = useState<string[] | null>(null)
  const [agents, setAgents] = useState<1 | 2 | null>(null), [trouble, setTrouble] = useState('')
  useEffect(() => { library<{ folders: string[] }>('folders').then(got => setFolders(got.folders)).catch(() => {}) }, [seen])
  const changed = (got: { folders: string[] }) => setFolders(got.folders)
  const now = agents ?? info?.connections.settings.agents
  async function choose(count: 1 | 2) {
    setAgents(count)
    setTrouble('')
    try { await library('set_agents', { count }); await reload() } catch (error) { setTrouble(why(error)) }
    setAgents(null)
  }
  const people = info?.connections.contacts ?? []
  return (<>
    <Row title="Two agents" note="Two jobs at the same time, each in its own window." below={trouble && <p role="alert">{trouble}</p>}>
      {now && <Choice name="Two agents" value={now} onChange={count => void choose(count)} options={[[2, 'When it helps'], [1, 'Always one']]} />}
    </Row>
    <Row wide title="Always asks first" note="It shows you a card and waits for you. This can’t be turned off.">
      <div className="chips">{['Sending', 'Deleting', 'Paying', 'Running a command'].map(what => <span key={what}><Lock aria-hidden="true" size={14} />{what}</span>)}</div>
    </Row>
    <Row wide title="People" note="So “tell Mom” reaches the right person. After a message to someone new it may offer to save them.">
      <Lines none="Nobody yet." lines={people.map(one => ({ id: `${one.app} ${one.alias}`, plain: named(one.alias), text: <>{named(one.alias)} <small>{first(one.app)}, {one.app === 'whatsapp' ? `+${one.address.replace(/^\+/, '')}` : one.address}</small></> }))}
        onRemove={async line => { const one = people.find(person => `${person.app} ${person.alias}` === line.id)!; await library('delete_contact', { app: one.app, alias: one.alias }); removed.set(line.id, one); await reload() }}
        onBack={async line => { await library('add_contact', removed.get(line.id)!); await reload() }} />
      <Person onAdded={reload} />
    </Row>
    <Row wide title="Trusted folders" note="Here it may change files without asking. You add one on the card that asks about its files.">
      {folders && <Lines none="None." lines={folders.map(path => ({ id: path, plain: path, text: <>{folder(path).at(-1)} <small>{folder(path).slice(0, -1).join(' › ')}</small></> }))}
        onRemove={line => library<{ folders: string[] }>('untrust_folder', { path: line.id }).then(changed)} onBack={line => library<{ folders: string[] }>('trust_folder', { path: line.id }).then(changed)} />}
    </Row>
  </>)
}
const removed = new Map<string, { app: string; alias: string; address: string }>()
const named = (alias: string) => alias.replace(/(^|[\s-])\p{L}/gu, letter => letter.toUpperCase())  // kept in small letters
const first = (text: string) => text === 'whatsapp' ? 'WhatsApp' : text.charAt(0).toUpperCase() + text.slice(1)

/** Somebody urPal should know: the name you use, the app, and the number, email or username there. */
function Person({ onAdded }: { onAdded: () => Promise<unknown> }) {
  const [open, setOpen] = useState(false), [alias, setAlias] = useState(''), [app, setApp] = useState('WhatsApp'), [address, setAddress] = useState(''), [said, setSaid] = useState('')
  const alive = useAlive()
  if (!open) return <button type="button" className="btn" onClick={() => setOpen(true)}>Add someone</button>
  async function add() {
    setSaid('')
    try {
      await library('add_contact', { app, alias, address })
      await onAdded()
      if (!alive.current) return
      setOpen(false)
      setAlias('')
      setAddress('')
    } catch (error) { if (alive.current) setSaid(why(error)) }
  }
  return (
    <form className="person" onSubmit={event => { event.preventDefault(); void add() }}>
      <div>
        <input className="field" value={alias} onChange={event => setAlias(event.target.value)} placeholder="Name" aria-label="Name" maxLength={60} autoFocus spellCheck={false} autoComplete="off" />
        <input className="field" value={app} onChange={event => setApp(event.target.value)} placeholder="App" aria-label="App" maxLength={40} spellCheck={false} autoComplete="off" />
        <input className="field" value={address} onChange={event => setAddress(event.target.value)} placeholder="Number, email or username" aria-label="Number, email or username" maxLength={320} spellCheck={false} autoComplete="off" />
        <button type="submit" className="btn" disabled={!alias.trim() || !app.trim() || !address.trim()}>Add</button>
        <button type="button" className="btn" onClick={() => setOpen(false)}>Never mind</button>
      </div>
      {said && <p role="alert">{said}</p>}
    </form>
  )
}

/* ---- look ---- */

/** The new cursor turns into what it's doing (Shifter.cs): here it does so while the pointer is on it. */
const SHIFTER = <svg viewBox="0 0 20 20" aria-hidden="true" className="shifter"><path /></svg>
const PAL = (
  <svg viewBox="0 0 20 20" aria-hidden="true">
    <path d="M1.6 1.6 7.2 17l2.9-6.9L17 7.2z" fill="var(--on)" stroke="#fff" strokeWidth="1.1" strokeLinejoin="round" />
    <rect x="10.4" y="12" width="11.6" height="7.4" rx="3.7" fill="var(--on)" stroke="#fff" strokeWidth="1" />
    <path d="M14.4 14.6v2.2M18 14.6v2.2" stroke="#fff" strokeWidth="1.5" strokeLinecap="round" />
  </svg>
)
const CURSOR: Record<(typeof CURSORS)[number], { name: string; what: string; picture: React.ReactNode }> = {
  shifter: { name: 'Shifter', what: 'Turns into what it’s doing', picture: SHIFTER },
  pal: { name: 'Pal', what: 'The one from before, with eyes', picture: PAL },
}

export function Look({ shared: { film } }: { shared: Shared }) {
  const [look, setLook] = useFastLook(), [cursor, setCursor] = useCursor(), [told, setTold] = useCursorWords(), [printed, setPrinted] = useReceipt()
  const [summon, setSummon] = usePref(SUMMON, false), [full, setFull] = usePref(FULLSCREEN, true)
  return (<>
    <Row title="Colour" note="For the bar at the top, the cursor and this window.">
      <div className="dots" role="radiogroup" aria-label="Colour">
        {FAST_LOOKS.map(one => <button key={one.id} type="button" role="radio" aria-checked={one.id === look} title={one.name} aria-label={one.name} style={{ background: `linear-gradient(90deg,${one.from},${one.to})` }} onClick={() => setLook(one.id)} />)}
      </div>
    </Row>
    <Row wide title="Cursor" note="What you see on the screen while it works.">
      <div className="cursors" role="radiogroup" aria-label="Cursor">
        {CURSORS.map(one => <button key={one} type="button" role="radio" aria-checked={one === cursor} onClick={() => setCursor(one)}>{CURSOR[one].picture}<span><b>{CURSOR[one].name}</b>{CURSOR[one].what}</span></button>)}
      </div>
    </Row>
    <Row title="Words at the cursor" note="What it’s doing, in a few words beside it."><Switch name="Words at the cursor" on={told} onChange={setTold} /></Row>
    <Row title="Receipt" note="Prints each thing it finishes at the edge of the screen. At the end you get the whole slip, with an Undo where that’s possible."><Switch name="Receipt" on={printed} onChange={setPrinted} /></Row>
    <Row title="Hide until I need it" note="Push the pointer against the top of the screen to get the bar back."><Switch name="Hide until I need it" on={summon} onChange={setSummon} /></Row>
    <Row title="Hide over full-screen apps" note="Games, videos and presentations stay free."><Switch name="Hide over full-screen apps" on={full} onChange={setFull} /></Row>
    <Row title="Show in screen recordings" note="So you can film it while it works. Off again the next time it starts."><Switch name="Show in screen recordings" on={film} onChange={on => postToLauncher(`recordings ${on ? 'on' : 'off'}`)} /></Row>
  </>)
}

/* ---- privacy ---- */

const SHARED: [string, boolean][] = [
  ['What you ask, and your last requests', true],
  ['The window it works in', true],
  ['The names of your other open windows', false],
  ['Pictures and words of other windows, for longer requests', false],
]

export function Privacy({ shared: { info, reload } }: { shared: Shared }) {
  const [less, setLess] = usePref('urpal-share-less', false)
  const notes = info?.connections.memories ?? []
  return (<>
    <Row title="Share less with Gemini" note={less ? 'It gets only the windows your request is about. You may have to name the others yourself.' : 'It also gets what else is open, so you don’t have to explain.'}
      below={<div className="gives">{SHARED.map(([what, always]) => <div key={what} data-no={less && !always || undefined}>{less && !always ? <Minus aria-label="Not shared" size={16} /> : <Check aria-label="Shared" size={16} />}<span><s>{what}</s></span></div>)}</div>}>
      <Switch name="Share less with Gemini" on={less} onChange={setLess} />
    </Row>
    <Row wide title="What it remembers" note="Kept on this PC, and sent along with your requests.">
      <Lines none="Nothing yet." lines={notes.map(one => ({ id: String(one.id), plain: one.note, text: one.note }))}
        onRemove={async line => { await library('delete_memory', { id: Number(line.id) }); await reload() }} onBack={async line => { await library('add_memory', { note: line.plain }); await reload() }} />
      <Write name="Something to remember" placeholder="I like an aisle seat" button="Remember" does={async note => { await library('add_memory', { note }); await reload() }} />
    </Row>
    <Forget onForgotten={reload} />
  </>)
}

function Forget({ onForgotten }: { onForgotten: () => Promise<unknown> }) {
  const [step, setStep] = useState<'' | 'sure' | 'done'>(''), [trouble, setTrouble] = useState('')
  const box = useRef<HTMLDivElement>(null), keep = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (step !== 'sure' || !box.current) return
    glide(box.current, { opacity: 0, transform: 'translateX(10px)' }, { opacity: 1, transform: 'none' }, 260)
    keep.current?.focus({ preventScroll: true })
  }, [step])
  async function forget() {
    setTrouble('')
    try { await library('forget_everything'); await onForgotten(); setStep('done') } catch (error) { setTrouble(why(error)); setStep('') }
  }
  return (
    <Row title="Forget everything" below={trouble && <p role="alert">{trouble}</p>}
      note={step === 'sure' ? 'That can’t be undone, and what it did before can’t be taken back after it.' : 'Your requests, its answers, what it remembers and its log. People and trusted folders stay.'}>
      <div ref={box} style={{ display: 'flex', gap: 8 }}>
        {step === 'done' ? <State>Forgotten</State> : step === 'sure' ? <>
          <button type="button" className="btn" onClick={() => void forget()}>Yes, all of it</button>
          <button ref={keep} type="button" className="btn" onClick={() => setStep('')}>Keep it</button>
        </> : <button type="button" className="btn" onClick={() => setStep('sure')}>Forget</button>}
      </div>
    </Row>
  )
}
