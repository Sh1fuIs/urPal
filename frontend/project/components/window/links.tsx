'use client'

import { Check, Copy, ExternalLink } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { encode } from 'uqr'
import { postToLauncher, usePref } from '@/lib/jarvis/launcher'
import { library, type UpdateInfo } from '@/lib/jarvis/library'
import { WINDOW_TOO } from '@/lib/jarvis/pages'
import { quotaLeft } from '@/lib/jarvis/quota'
import { useReport } from '../jarvis/report-problem'
import { Filling, Act, Bar, Lines, Row, State, Switch, useAlive, why, Write } from './parts'
import type { Info, Remote, Shared } from './shared'

/* ---- connections ---- */

const WATCH_MS = 1500

/** A text to paste somewhere else: one click copies it. */
function Copied({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  const alive = useAlive()
  async function copy() {
    try { await navigator.clipboard.writeText(text) } catch { return }
    setDone(true)
    window.setTimeout(() => { if (alive.current) setDone(false) }, 1600)
  }
  return <button type="button" className="copy" title="Copy" onClick={() => void copy()}><span>{text}</span>{done ? <Check aria-label="Copied" size={14} /> : <Copy aria-hidden="true" size={14} />}</button>
}

export const chromeOf = (info: Info | null) => {
  const chrome = info?.connections.apps.find(app => app.id === 'chrome')
  return { known: !!chrome, ok: !!chrome?.ok && !chrome.old && !chrome.updating, old: !!chrome?.old, updating: !!chrome?.updating, version: chrome?.version ?? '' }
}

function Chrome({ info, reload }: { info: Info | null; reload: () => Promise<unknown> }) {
  const chrome = chromeOf(info)
  const [where, setWhere] = useState<{ folder?: string; store?: string } | null>(null)
  useEffect(() => {
    if (!where || chrome.ok) return
    const timer = window.setInterval(() => void reload(), WATCH_MS)  // it says Connected by itself
    return () => window.clearInterval(timer)
  }, [where, chrome.ok, reload])
  async function begin() {
    const got = await library<{ ok: boolean; folder?: string; store?: string; error?: string }>('connect_chrome')
    if (!got.ok) return got.error || 'The extension folder is missing.'
    setWhere(got)
  }
  const note = chrome.old ? `Chrome has an older urPal extension (${chrome.version}). Add the new one: it takes its place.` : 'So it can work in tabs of its own, next to yours.'
  return (
    <Row title="Chrome" note={note} below={where && !chrome.ok && (
      <ol className="steps">
        {where.store && <li><i>1</i><div>The short way: add it from the Chrome Web Store.<br /><button type="button" className="btn" style={{ marginTop: 6 }} onClick={() => void library('open_chrome_store').catch(() => {})}>Open the store<ExternalLink aria-hidden="true" size={14} /></button></div></li>}
        <li><i>{where.store ? 'or' : 1}</i><div>Open this address in Chrome.<br /><Copied text="chrome://extensions" /></div></li>
        <li><i>2</i><div>Turn on “Developer mode” at the top right, then press “Load unpacked”.</div></li>
        <li><i>3</i><div>Paste this folder and press “Select Folder”. That’s all: this page says Connected by itself.<br /><Copied text={where.folder ?? ''} /></div></li>
      </ol>
    )}>
      {chrome.ok ? <State>Connected</State> : chrome.updating ? <State off>Updating</State> : <>
        {chrome.known && !chrome.old && <State off>Not connected</State>}
        {where ? <button type="button" className="btn" onClick={() => setWhere(null)}>Never mind</button> : <Act busy="One moment" does={begin} name={chrome.old ? 'Update the Chrome extension' : 'Connect Chrome'}>{chrome.old ? 'Update it' : 'Connect'}</Act>}
      </>}
    </Row>
  )
}

const TESTED: Record<string, string> = { ok: 'It works', invalid: 'Google says no', offline: 'No internet', missing: 'No key yet' }

function GeminiKey({ slot, title, note, info, reload }: { slot: 'main' | 'backup'; title: string; note: string; info: Info | null; reload: () => Promise<unknown> }) {
  const key = info?.connections.keys[slot]
  const [open, setOpen] = useState(false), [said, setSaid] = useState('')
  return (
    <Row title={title} note={key?.set ? `Ends in ${key.ends}. ${note}` : note} below={open
      ? <Write secret name={title} placeholder="Paste the key from Google AI Studio" button="Save" busy="Checking" onLeave={() => setOpen(false)}
        does={async text => { const { message } = await library<{ message: string }>('set_key', { slot, key: text }); await reload(); setSaid(message); setOpen(false) }} />
      : said && <p role="status">{said}</p>}>
      {key && !open && <>
        {key.set && <Act busy="Testing" name={`Test: ${title}`} does={async () => TESTED[(await library<{ state: string }>('test_key', { slot })).state] ?? 'No answer'}>Test</Act>}
        <button type="button" className="btn" onClick={() => { setSaid(''); setOpen(true) }}>{key.set ? 'Change' : 'Add'}</button>
        {key.set && slot === 'backup' && <Act name="Remove the backup key" does={async () => { const { message } = await library<{ message: string }>('set_key', { slot, key: '' }); await reload(); setSaid(message) }}>Remove</Act>}
      </>}
    </Row>
  )
}

function Code({ text }: { text: string }) {
  const code = useMemo(() => encode(text, { border: 3 }), [text])
  const path = code.data.flatMap((line, y) => line.map((dark, x) => dark ? `M${x} ${y}h1v1h-1z` : '')).join('')
  return <svg viewBox={`0 0 ${code.size} ${code.size}`} role="img" aria-label="Code to scan with your phone" shapeRendering="crispEdges"><path d={path} fill="#000" /></svg>
}

/** Use urPal from a phone (remote.py): it scans a code, and from then on both talk through urPal's relay, which can't read along. */
function Phones({ info, reload }: { info: Info | null; reload: () => Promise<unknown> }) {
  const first = info?.connections.remote
  const [remote, setRemote] = useState<Remote | undefined>(first), [link, setLink] = useState<{ url: string; until: number; had: number } | null>(null), [trouble, setTrouble] = useState('')
  useEffect(() => { if (first) setRemote(first) }, [first])
  useEffect(() => {
    if (!link) return
    const timer = window.setInterval(() => {
      library<Remote>('remote_info').then(got => { setRemote(got); if (got.phones.length > link.had || !got.pairing || Date.now() > link.until) setLink(null) }).catch(() => {})
    }, WATCH_MS)
    return () => window.clearInterval(timer)
  }, [link])
  useEffect(() => () => { void library('remote_cancel').catch(() => {}) }, [])  // the code is for now only
  if (!remote?.available) return null
  async function pair() {
    setTrouble('')
    try {
      const got = await library<{ url: string; expires: number }>('remote_pair')
      setLink({ url: got.url, until: Date.now() + got.expires * 1000, had: remote!.phones.length })
    } catch (error) { setTrouble(why(error)) }
  }
  const set = (action: string, fields = {}) => library<Remote>(action, fields).then(got => { setRemote(got); void reload() })
  return (<>
    <Row wide title="Your phone" note="Give it work and answer its cards from anywhere. What goes between them is locked: only your PC and your phone can read it.">
      {remote.phones.length > 0 && <Lines none="" lines={remote.phones.map(one => ({ id: one.id, plain: one.name, text: <>{one.name} <small>{one.online ? 'Online' : 'Not online now'}</small></> }))} onRemove={line => set('remote_remove', { id: line.id })} />}
      {link ? <div className="phone"><Code text={link.url} /><div>
        <p>Point your phone’s camera at this and open the page. It works for ten minutes, for one phone.</p>
        <button type="button" className="btn" style={{ marginTop: 12 }} onClick={() => { setLink(null); void library('remote_cancel').catch(() => {}) }}>Never mind</button>
      </div></div> : <button type="button" className="btn" onClick={() => void pair()}>{remote.phones.length ? 'Add another phone' : 'Connect a phone'}</button>}
      {trouble && <p role="alert">{trouble}</p>}
    </Row>
    {remote.phones.length > 0 && <Row title="Pictures on your phone" note="A card on the phone also shows a picture of the app it’s about."><Switch name="Pictures on your phone" on={remote.screenshots} onChange={on => void set('remote_screenshots', { on }).catch(() => {})} /></Row>}
  </>)
}

export function Connections({ shared: { info, reload } }: { shared: Shared }) {
  const quota = info?.quota, left = quota ? quotaLeft(quota) : 0
  const used = quota?.limited.length ? 'Some of today is used up already. ' : ''
  return (<>
    <Chrome info={info} reload={reload} />
    <GeminiKey slot="main" title="Gemini key" note="What urPal thinks with. It’s kept on this PC." info={info} reload={reload} />
    <GeminiKey slot="backup" title="Backup key" note="Takes over when the first one is used up for the day." info={info} reload={reload} />
    {quota && info.connections.keys.main.set && <Row title="Left today" note={`${used}About ${quota.requests} of ${quota.estimate} requests used. New at ${quota.resets}.`}><Bar part={left} />{left}%</Row>}
    <Phones info={info} reload={reload} />
  </>)
}

/* ---- about ---- */

export function About({ shared: { update, setUpdate, updater, info, reload } }: { shared: Shared }) {
  const [too, setToo] = usePref(WINDOW_TOO, true)
  const [looks, setLooks] = useState<boolean | null>(null), [report, setReport] = useState(false)
  const busy = updater.state === 'working' || updater.state === 'started'
  const on = looks ?? info?.connections.settings.updates ?? true
  async function again() {
    const got = await library<UpdateInfo>('update_check', { force: true })
    setUpdate(got)
    return got.newer ? undefined : got.latest ? 'You have the newest' : 'No answer from GitHub'
  }
  return (<>
    <Row title={update ? `Version ${update.current}` : 'Version'} note={update?.newer ? `${update.latest} is ready. Your key, history and settings are kept.` : update?.latest ? 'The newest one.' : undefined}
      below={updater.message && <>{busy && <Filling name="Download" part={updater.part} />}<p role="status">{updater.message}{updater.state === 'error' && <> <button type="button" className="link" onClick={() => void library('open_releases').catch(() => {})}>Get it from GitHub</button></>}</p></>}>
      <button type="button" className="btn" onClick={() => void library('open_releases').catch(() => {})}>What’s new<ExternalLink aria-hidden="true" size={14} /></button>
      {update?.newer ? <button type="button" className="btn" data-main disabled={busy} onClick={() => void updater.start()}>{updater.state === 'working' ? 'Downloading' : updater.state === 'started' ? 'Installing' : 'Update now'}</button>
        : <Act busy="Looking" does={again}>Look again</Act>}
    </Row>
    <Row title="Look for updates when it starts"><Switch name="Look for updates when it starts" on={on} onChange={async next => { setLooks(next); await library('set_updates', { on: next }).catch(() => {}); await reload(); setLooks(null) }} /></Row>
    <Row title="Have this window ready" note={too ? 'It starts with urPal and waits in the taskbar.' : 'It opens from urPal’s icon by the clock.'}><Switch name="Have this window ready" on={too} onChange={setToo} /></Row>
    <Row title="Report a problem" note="You read the report before it goes out." below={report && <Report onClose={() => setReport(false)} />}>
      {!report && <button type="button" className="btn" onClick={() => setReport(true)}>Write a report</button>}
    </Row>
    <Row title="Quit urPal" note="It stops what it’s doing, and the bar at the top goes too."><button type="button" className="btn" onClick={() => postToLauncher('quit')}>Quit</button></Row>
  </>)
}

function Report({ onClose }: { onClose: () => void }) {
  const { what, setWhat, log, setLog, include, setInclude, state, open } = useReport(null)
  const [reading, setReading] = useState(false)
  if (state === 'sent') return <div className="report"><p>GitHub is open in your browser with your report filled in. Check it, then press “Submit new issue”.</p><div><button type="button" className="btn" onClick={onClose}>Done</button></div></div>
  return (
    <div className="report">
      <textarea className="field" rows={3} value={what} onChange={event => setWhat(event.target.value)} maxLength={1500} placeholder="What went wrong? Tell it in your own words." aria-label="What went wrong?" autoFocus />
      {log && <div><label><Switch name="Send the log of my last task along" on={include} onChange={setInclude} />With the log of my last task</label>{include && <button type="button" className="btn" aria-expanded={reading} onClick={() => setReading(!reading)}>{reading ? 'Hide it' : 'Read it'}</button>}</div>}
      {include && log && reading && <textarea className="field log" value={log} onChange={event => setLog(event.target.value)} spellCheck={false} aria-label="The log that goes along" />}
      <p>This goes on a public GitHub page. Your user folder, emails, long numbers and keys are hidden already; read the rest first.</p>
      {state === 'error' && <p role="alert">The browser didn’t open. Try again.</p>}
      <div><button type="button" className="btn" onClick={onClose}>Never mind</button><button type="button" className="btn" data-main disabled={state === 'loading'} onClick={() => void open()}>Open on GitHub<ExternalLink aria-hidden="true" size={14} /></button></div>
    </div>
  )
}
