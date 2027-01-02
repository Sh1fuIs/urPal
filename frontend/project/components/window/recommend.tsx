'use client'

import { Check } from 'lucide-react'
import { useEffect, useState } from 'react'
import { EAR_ASKED, EAR_SHOWN, earWanted, mb, progress, type Ear } from '@/lib/jarvis/ear'
import { postToLauncher } from '@/lib/jarvis/launcher'
import { loadPrefs, prefValue, setPrefValue } from '@/lib/jarvis/prefs'
import { Filling } from './parts'

const SOUND = [9, 17, 30, 20, 38, 26, 44, 30, 18, 34, 22, 12]  // how high its bars are
const LINES = [58, 42, 50]  // how long the written lines are

/** What you say on the left, what it writes on the right. */
const Picture = () => (
  <svg viewBox="0 0 220 64" width="220" height="64" aria-hidden="true">
    {SOUND.map((high, at) => <rect key={at} className="sound" style={{ animationDelay: `${at * -170}ms` }} x={at * 9} y={32 - high / 2} width="4" height={high} rx="2" />)}
    {LINES.map((long, at) => <rect key={at} className="written" x="148" y={14 + at * 15} width={long} height="6" rx="3" />)}
  </svg>
)

/** Shown before anything else in the main window, once: urPal's recommendation for listening. */
export function Recommend({ ear: { ear, busy, part, get, stop }, seen, onOpen }: { ear: Ear; seen: number; onOpen: (open: boolean) => void }) {
  const [open, setOpen] = useState(false), [began, setBegan] = useState(false)
  const wanted = earWanted(ear)
  useEffect(() => { if (wanted) void loadPrefs().then(() => { if (prefValue(EAR_ASKED) !== 'on') setOpen(true) }) }, [wanted])
  useEffect(() => { if (open && document.visibilityState === 'visible') setPrefValue(EAR_SHOWN, 'on') }, [open, seen])
  useEffect(() => onOpen(open), [open, onOpen])
  if (!open || !ear) return null
  const close = () => { setPrefValue(EAR_ASKED, 'on'); setOpen(false) }
  const ready = began && ear.state === 'ready', stuck = ear.state === 'stuck'
  return (
    <section className="first" aria-labelledby="first-title">
      {!busy && !ready && <button type="button" className="later" onClick={close}>Not now</button>}
      <Picture />
      <h1 id="first-title">{ready ? 'Cohere is ready' : 'Better listening'}</h1>
      <p>{ready ? 'It works from the next time you talk to urPal. You can switch back on the Voice page.'
        : 'We recommend Cohere Transcribe. It writes down what you say, fast and right on your PC, and helps Gemini catch more of your words.'}</p>
      <div className="do">
        {busy ? <><Filling name="Cohere" part={part} /><span role="status">{progress(ear)}</span></>
          : ready ? <button type="button" className="btn" data-main onClick={close}><Check aria-hidden="true" size={16} />Done</button>
            : stuck ? <><button type="button" className="btn" data-main onClick={() => { setPrefValue(EAR_ASKED, 'on'); postToLauncher('restart') }}>Restart Fast urPal</button><span role="alert">{ear.message}</span></>
              : <><button type="button" className="btn" data-main onClick={() => { setBegan(true); get() }}>{ear.state === 'failed' ? 'Try again' : `Download · ${mb(ear.size)} MB`}</button>
                <span role={ear.message ? 'alert' : undefined}>{ear.message || 'Free. Gemini still hears you too, as before.'}</span></>}
      </div>
      {busy && <div className="aside"><button type="button" className="link" onClick={close}>Go on in the background</button>{ear.state === 'getting' && <button type="button" className="link" onClick={stop}>Cancel</button>}</div>}
    </section>
  )
}
