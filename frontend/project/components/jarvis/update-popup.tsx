import { X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { library, type UpdateInfo } from '@/lib/jarvis/library'
import { useUpdateNow } from '@/lib/jarvis/update-now'
import type { PondLook } from '@/lib/jarvis/koi-pond'
import { PondCard } from './pond-card'

/** Asks the backend once per launch whether a newer urPal is on GitHub. */
export function useUpdate() {
  const [update, setUpdate] = useState<UpdateInfo | null>(null)
  useEffect(() => {
    // Asked again when it fails: it also says which version this is, and Connect Chrome waits for that.
    let again: number | undefined
    const ask = (left: number) => {
      library<UpdateInfo>('update_check').then(setUpdate).catch(() => { if (left) again = window.setTimeout(() => ask(left - 1), 2000) })
    }
    ask(3)
    return () => window.clearTimeout(again)
  }, [])
  return update
}

/** "Version x is ready" under the closed island, on koi water. Update now downloads, checks and installs it. */
export function UpdatePopup({ update, visible, look }: { update: UpdateInfo | null; visible: boolean; look: PondLook }) {
  const [dismissed, setDismissed] = useState(false)
  const updater = useUpdateNow()
  if (!update?.newer || !update.latest || dismissed || !visible) return null
  const busy = updater.state === 'working' || updater.state === 'started'
  const about = updater.message || 'Downloads the new version from urPal\'s GitHub page and installs it. Your key, history and settings are kept.'
  const byHand = updater.state === 'error' && <> <button type="button" className="underline" onClick={() => void library('open_releases').catch(() => {})}>Download it yourself</button></>
  return (
    // The window is cut out along this dialog's own corners (Launcher.cs): as round as the card, so nothing shows behind it.
    <dialog open aria-labelledby="update-title"
      className="pointer-events-auto fixed top-[68px] left-1/2 m-0 w-[340px] -translate-x-1/2 rounded-[26px] border-0 bg-transparent p-0 animate-in fade-in slide-in-from-top-2 duration-300">
      <PondCard look={look}>
        <h2 id="update-title" className="pond-card-title">Update available</h2>
        <button type="button" aria-label="Close" onClick={() => setDismissed(true)} className="absolute top-0.5 right-[-6px] grid size-8 place-items-center rounded-full hover:bg-[var(--card-veil)]">
          <X className="size-[18px]" strokeWidth={2.6} aria-hidden="true" />
        </button>
        <p className="mt-1 text-[14.5px] font-semibold">Version {update.latest} is ready. You have {update.current}.</p>
        {busy ? <div className="pond-card-bar" role="progressbar" aria-label="Download" aria-valuenow={Math.round(updater.part)}><i style={{ width: `${updater.part}%` }} /></div>
          : <div className="mt-3.5 flex gap-2">
            <button type="button" onClick={() => void updater.start()} className="pond-card-first">Update now</button>
            <button type="button" onClick={() => setDismissed(true)} className="pond-card-second">Later</button>
          </div>}
        <p className="mt-3 text-[12px] leading-snug font-medium" role="status">{about}{byHand}</p>
      </PondCard>
    </dialog>
  )
}
