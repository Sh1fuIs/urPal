import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'

// The styles a copy of the box needs so its text wraps exactly like the box's.
const COPIED = ['boxSizing', 'width', 'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft', 'borderTopWidth',
  'borderRightWidth', 'borderBottomWidth', 'borderLeftWidth', 'fontFamily', 'fontSize', 'fontWeight', 'fontStyle',
  'letterSpacing', 'lineHeight', 'textTransform', 'wordSpacing', 'tabSize', 'textIndent'] as const

/** Where the caret sits in a text box, in px from the box's top-left (scrolling included). */
function caretSpot(box: HTMLTextAreaElement, index: number) {
  const copy = document.createElement('div')
  const style = getComputedStyle(box)
  for (const name of COPIED) copy.style[name] = style[name]
  Object.assign(copy.style, { position: 'absolute', top: '0', left: '-9999px', visibility: 'hidden', whiteSpace: 'pre-wrap', overflowWrap: 'break-word' })
  copy.textContent = box.value.slice(0, index)
  const mark = document.createElement('span')
  mark.textContent = box.value.slice(index) || '.'
  copy.appendChild(mark)
  document.body.appendChild(copy)
  const spot = { x: mark.offsetLeft, y: mark.offsetTop - box.scrollTop }
  copy.remove()
  return spot
}

/**
 * A soft caret for the prompt box: what you type shows at once, and the caret glides after it a moment later
 * instead of jumping, then blinks gently once you stop. It stands in for the box's own caret (hidden in CSS).
 * It shows while the box has focus, or while urPal is catching your keys for it without focus (the launcher
 * marks the form with data-urpal-typing).
 */
export function SmoothCaret({ box, value }: { box: RefObject<HTMLTextAreaElement | null>; value: string }) {
  const [spot, setSpot] = useState<{ x: number; y: number } | null>(null)
  const [shown, setShown] = useState(false)
  const [moving, setMoving] = useState(false)
  const rest = useRef(0)
  const last = useRef<{ x: number; y: number } | null>(null)

  const update = useRef(() => {})
  update.current = () => {
    const el = box.current
    if (!el) return
    const typing = el === document.activeElement || el.form?.dataset.urpalTyping === '1'
    // A selection shows as a highlight; the caret steps aside.
    const collapsed = el.selectionStart === el.selectionEnd
    setShown(typing && collapsed)
    if (!typing || !collapsed) return
    const next = caretSpot(el, el.selectionEnd ?? el.value.length)
    if (last.current && last.current.x === next.x && last.current.y === next.y) return
    last.current = next
    setSpot(next)
    setMoving(true)
    window.clearTimeout(rest.current)
    rest.current = window.setTimeout(() => setMoving(false), 600)
  }

  useLayoutEffect(() => { update.current() }, [value])
  useEffect(() => {
    const el = box.current
    if (!el) return
    const run = () => update.current()
    const events = ['focus', 'blur', 'select', 'keyup', 'pointerup', 'scroll', 'input'] as const
    for (const name of events) el.addEventListener(name, run)
    document.addEventListener('selectionchange', run)
    window.addEventListener('resize', run)
    // The launcher's no-focus typing marks the form while it catches keys.
    const watch = new MutationObserver(run)
    if (el.form) watch.observe(el.form, { attributes: true, attributeFilter: ['data-urpal-typing'] })
    return () => {
      for (const name of events) el.removeEventListener(name, run)
      document.removeEventListener('selectionchange', run)
      window.removeEventListener('resize', run)
      watch.disconnect()
      window.clearTimeout(rest.current)
    }
  }, [box])

  if (!spot) return null
  const height = box.current ? box.current.clientHeight : 0
  const visible = shown && spot.y > -4 && spot.y < height - 8
  return (
    <span aria-hidden="true" data-moving={moving} className="smooth-caret"
      style={{ transform: `translate(${spot.x}px, ${spot.y}px)`, opacity: visible ? undefined : 0 }} />
  )
}
