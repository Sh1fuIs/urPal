'use client'

import { ArrowLeft } from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react'
import { useCursor, usePref } from '@/lib/jarvis/launcher'
import { FAST_LOOKS, useFastLook } from '@/lib/jarvis/looks'
import { Home } from './home'
import { About, chromeOf, Connections } from './links'
import { calm, glide } from './parts'
import { News } from './news'
import { Recommend } from './recommend'
import { Ring } from './ring'
import { Look, Privacy, Tasks, Voice } from './settings'
import { spaced, stateOf, useShared, type Shared } from './shared'

const PAGES = [['home', 'Home', Home], ['voice', 'Voice', Voice], ['tasks', 'Tasks', Tasks], ['look', 'Look', Look], ['privacy', 'Privacy', Privacy], ['connections', 'Connections', Connections], ['about', 'About', About]] as const
type Page = (typeof PAGES)[number][0]
const TRAVEL = 480, BACK = 420, LINE = 24, LINES = 14

/** What each word says at the right: how it stands, without going in. */
function useWords(shared: Shared): Record<Page, string> {
  const { island, info, keys, update, guide } = shared
  const [look] = useFastLook(), [cursor] = useCursor(), [less] = usePref('urpal-share-less', false)
  const chrome = chromeOf(info)
  return {
    home: stateOf(island.now, keys).word,
    voice: guide === 'word' ? '“Hey Pal” is in here' : keys ? spaced(keys) : 'The microphone in the bar',
    tasks: info ? (info.connections.settings.agents === 2 ? 'Two agents when it helps' : 'Always one agent') : '',
    look: `${FAST_LOOKS.find(one => one.id === look)?.name}, ${cursor === 'pal' ? 'Pal' : 'Shifter'}`,
    privacy: less ? 'Sharing less' : 'Sharing the normal way',
    connections: !info ? '' : !info.connections.keys.main.set ? 'No Gemini key yet' : chrome.ok ? 'Chrome and Gemini' : chrome.old ? 'Chrome needs an update' : 'Gemini, without Chrome',
    about: !update ? '' : update.newer ? `${update.latest} is ready` : update.latest ? `${update.current}, the newest` : update.current,
  }
}

/** From the big word to the small title over its page. */
function way(word: HTMLElement, title: HTMLElement) {
  const from = word.getBoundingClientRect(), to = title.getBoundingClientRect(), size = (of: HTMLElement) => parseFloat(getComputedStyle(of).fontSize)
  return `translate(${from.left - to.left}px,${from.top + from.height / 2 - to.top - to.height / 2}px) scale(${size(word) / size(title)})`
}

export function MainWindow() {
  const shared = useShared(), says = useWords(shared)
  const [look] = useFastLook(), tone = FAST_LOOKS.find(one => one.id === look)!
  const [page, setPage] = useState<Page | null>(null)
  const words = useRef(new Map<Page, HTMLElement>()), inside = useRef<HTMLElement>(null), title = useRef<HTMLHeadingElement>(null), rows = useRef<HTMLDivElement>(null), back = useRef<HTMLButtonElement>(null)
  const leaving = useRef(false), [first, setFirst] = useState(false)
  const { guide, setGuide } = shared
  useEffect(() => { if (guide === 'word') words.current.get('voice')?.closest('button')?.focus({ preventScroll: true }) }, [guide])

  // The word travels up and becomes the title; the lines come in one after the other.
  useLayoutEffect(() => {
    const word = page && words.current.get(page)
    if (!word || !inside.current || !title.current || !rows.current) return
    const from = way(word, title.current)
    word.style.visibility = 'hidden'
    glide(inside.current, { background: 'rgb(0 0 0/0)' }, { background: '#000' }, 260)
    glide(title.current, { transform: from }, { transform: 'none' }, TRAVEL)
    ;[...rows.current.children].slice(0, LINES).forEach((line, at) => glide(line, { opacity: 0, transform: 'translateY(12px)' }, { opacity: 1, transform: 'none' }, 360, { delay: 130 + at * LINE }))
    back.current?.focus({ preventScroll: true })
    return () => { word.style.visibility = '' }
  }, [page])

  const leave = useCallback(async () => {
    const word = page && words.current.get(page)
    if (!word || leaving.current || !inside.current || !title.current || !rows.current) return
    leaving.current = true
    const quick = calm(), gone: KeyframeAnimationOptions = { fill: 'forwards' }
    rows.current.animate([{ opacity: 1 }, { opacity: 0 }], { ...gone, duration: quick ? 1 : 140 })
    back.current?.animate([{ opacity: 1 }, { opacity: 0 }], { ...gone, duration: quick ? 1 : 140 })
    inside.current.animate([{ background: '#000' }, { background: 'rgb(0 0 0/0)' }], { ...gone, duration: quick ? 1 : 300 })
    await title.current.animate([{ transform: 'none' }, { transform: way(word, title.current) }], { ...gone, duration: quick ? 1 : BACK, easing: 'cubic-bezier(.22,1,.36,1)' }).finished.catch(() => {})
    leaving.current = false
    setPage(null)
  }, [page])

  // Back among the words: the keyboard is on the one it came from.
  const came = useRef<Page | null>(null)
  useEffect(() => {
    if (!page && came.current) words.current.get(came.current)?.closest('button')?.focus({ preventScroll: true })
    came.current = page
  }, [page])

  useEffect(() => {
    if (!page) return
    const key = (event: globalThis.KeyboardEvent) => { if (event.key === 'Escape' && !event.defaultPrevented || event.altKey && event.key === 'ArrowLeft') void leave() }
    const mouse = (event: MouseEvent) => { if (event.button === 3) void leave() }  // the back button on a mouse
    window.addEventListener('keydown', key)
    window.addEventListener('mouseup', mouse)
    return () => { window.removeEventListener('keydown', key); window.removeEventListener('mouseup', mouse) }
  }, [page, leave])

  function arrows(event: KeyboardEvent<HTMLElement>) {
    const step = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0
    if (!step) return
    event.preventDefault()
    const all = [...event.currentTarget.querySelectorAll('button')]
    all[(all.indexOf(document.activeElement as HTMLButtonElement) + step + all.length) % all.length]?.focus()
  }

  const [, name, Inside] = PAGES.find(([id]) => id === page) ?? []
  return (
    <main className="uw" style={{ '--on': tone.from, '--on2': tone.to } as CSSProperties}>
      <nav className="all" aria-label="urPal" data-guide={guide === 'word' || undefined} inert={page !== null} onKeyDown={arrows}>
        {PAGES.map(([id, word]) => (
          <button key={id} type="button" data-guided={guide === 'word' && id === 'voice' || undefined} onClick={() => { setGuide(guide === 'word' && id === 'voice' ? 'thing' : null); setPage(id) }}>
            <strong ref={element => { if (element) words.current.set(id, element) }}>{word}{guide === 'word' && id === 'voice' && <Ring x={18} y={0} />}</strong>
            <span data-now={id === 'home' && !stateOf(shared.island.now, shared.keys).calm || undefined}>{says[id]}</span>
          </button>
        ))}
      </nav>
      <Recommend ear={shared.ear} seen={shared.seen} onOpen={setFirst} />
      <News shared={shared} waits={first} />
      {Inside && (
        <section key={page} ref={inside} className="in" aria-label={name}>
          <div className="scroll">
            <header>
              <button ref={back} type="button" className="back" title="Back" aria-label="Back" onClick={() => void leave()}><ArrowLeft aria-hidden="true" size={20} strokeWidth={1.8} /></button>
              <h1 ref={title}>{name}</h1>
            </header>
            <div ref={rows} className="rows"><Inside shared={shared} /></div>
          </div>
        </section>
      )}
    </main>
  )
}
