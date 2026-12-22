import { Download, Sparkles, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { library, type UpdateInfo } from '@/lib/jarvis/library'
import { useUpdateNow } from '@/lib/jarvis/update-now'

/** Asks the backend once per launch whether a newer urPal is on GitHub. */
export function useUpdate() {
  const [update, setUpdate] = useState<UpdateInfo | null>(null)
  useEffect(() => {
    library<UpdateInfo>('update_check').then(setUpdate).catch(() => {})
  }, [])
  return update
}

/** "Version x is ready" under the closed island, in Fast urPal's orange there. Update now downloads, checks and installs it. */
export function UpdatePopup({ update, visible, side = 'top', fast = false }: { update: UpdateInfo | null; visible: boolean; side?: 'top' | 'left'; fast?: boolean }) {
  const [dismissed, setDismissed] = useState(false)
  const updater = useUpdateNow()
  if (!update?.newer || !update.latest || dismissed || !visible) return null
  return (
    // An open <dialog> is part of the island's clickable area (see Launcher.cs).
    <dialog open aria-labelledby="update-title"
      className={'pointer-events-auto fixed m-0 w-[340px] border-0 bg-transparent p-0 text-white animate-in fade-in duration-300 ' +
        (fast ? 'top-[68px] left-1/2 -translate-x-1/2 slide-in-from-top-2' : side === 'left' ? 'top-[calc(50%+44px)] left-4 slide-in-from-left-2' : 'top-[58px] left-1/2 -translate-x-1/2 slide-in-from-top-2')}>
      <div className={'rounded-[22px] border-[1.5px] p-4 shadow-[0_12px_32px_-8px_rgba(0,0,0,0.6)] ' + (fast ? 'border-[#ff8c00]/35 bg-[#16110c]' : 'border-[#ffd166]/40 bg-black')}>
        <div className="flex items-start gap-3">
          <span className={'grid size-10 shrink-0 place-items-center rounded-xl ' + (fast ? 'bg-[#ff8c00]/15 text-[#ffb347]' : 'bg-[#a5adff]/15 text-[#a5adff]')}>
            <Sparkles className="size-5 animate-[glance-twinkle_2.4s_ease-in-out_infinite]" strokeWidth={2.4} aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="update-title" className="text-[16px] font-extrabold">Update available</h2>
            <p className="mt-0.5 text-sm font-semibold text-white/70">
              Version {update.latest} is ready. You have {update.current}.
            </p>
          </div>
          <button type="button" aria-label="Close" onClick={() => setDismissed(true)}
            className="grid size-7 shrink-0 place-items-center rounded-lg text-white/60 hover:bg-white/10 hover:text-white">
            <X className="size-4" aria-hidden="true" />
          </button>
        </div>
        <div className="mt-3 flex gap-2">
          <button type="button" disabled={updater.state === 'working' || updater.state === 'started'} onClick={() => void updater.start()}
            className={'flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-extrabold focus-visible:outline-2 focus-visible:outline-white disabled:opacity-60 ' +
              (fast ? 'bg-[#ff8c00] text-[#2a1200] hover:bg-[#ff9d24]' : 'bg-[#a5adff] text-[#0b0b10] hover:bg-[#c4c9ff]')}>
            <Download className="size-4" strokeWidth={2.6} aria-hidden="true" /> {updater.state === 'working' ? 'Downloading…' : 'Update now'}
          </button>
          <button type="button" onClick={() => setDismissed(true)}
            className="rounded-full bg-white/10 px-4 py-2 text-sm font-bold hover:bg-white/20 focus-visible:outline-2 focus-visible:outline-white">
            Later
          </button>
        </div>
        <p className={'mt-2.5 text-[11px] font-semibold ' + (updater.state === 'error' ? 'text-[#ff8a8a]' : 'text-white/50')}>
          {updater.message || 'Downloads the new version from urPal\'s GitHub page and installs it. Your key, history and settings are kept.'}
          {updater.state === 'error' && <> <button type="button" className="underline" onClick={() => void library('open_releases').catch(() => {})}>Download it yourself</button></>}
        </p>
      </div>
    </dialog>
  )
}
