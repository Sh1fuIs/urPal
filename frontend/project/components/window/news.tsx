'use client'

import { useEffect, useState } from 'react'
import { EAR_ASKED, earWanted, mb, NEWS_SEEN, newsDue } from '@/lib/jarvis/ear'
import { usePref } from '@/lib/jarvis/launcher'
import { loadPrefs, prefValue, setPrefValue } from '@/lib/jarvis/prefs'
import type { Shared } from './shared'

const SOUND = [12, 24, 40, 28, 44, 20, 32, 14]  // how high its bars are

/** Somebody calls, and Pal's eyes open. */
const Picture = () => (
  <div className="calls" aria-hidden="true">
    <div>{SOUND.map((high, at) => <i key={at} style={{ height: high, animationDelay: `${at * 70}ms` }} />)}</div>
    <div><i /><i /></div>
  </div>
)

/** What's new, in the main window, once; after the recommendation for listening (recommend.tsx) was answered, never over it. Nothing is downloaded or turned on here: "Show me" leads to where that can be done (ring.tsx). */
export function News({ shared: { ear: { ear, busy }, seen, setGuide }, waits }: { shared: Shared; waits: boolean }) {
  const [open, setOpen] = useState(false), [asked] = usePref(EAR_ASKED, false)
  useEffect(() => {
    if (ear && !waits) void loadPrefs().then(() => { if (newsDue(ear) && !(earWanted(ear) && prefValue(EAR_ASKED) !== 'on') && document.visibilityState === 'visible') setOpen(true) })
  }, [ear, seen, waits, asked])
  useEffect(() => { if (open) setPrefValue(NEWS_SEEN, 'on') }, [open])
  if (!open || !ear) return null
  return (
    <section className="first news" aria-labelledby="first-title">
      <Picture />
      <small>New in urPal</small>
      <h1 id="first-title">Say “Hey Pal”</h1>
      <p>Start talking to urPal without touching the keyboard.</p>
      <div className="do">
        <button type="button" className="btn" onClick={() => setOpen(false)}>Not now</button>
        <button type="button" className="btn" data-main onClick={() => { setOpen(false); setGuide('word') }}>Show me</button>
      </div>
      <p className="need">{ear.there ? 'Off until you turn it on.' : busy ? 'Off until you turn it on. Cohere is on its way.' : `Optional. It uses Cohere, a free ${mb(ear.size)} MB download.`}</p>
    </section>
  )
}
