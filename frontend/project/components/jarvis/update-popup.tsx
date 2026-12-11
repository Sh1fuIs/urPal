import { Download, Sparkles, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { library, type UpdateInfo } from '@/lib/jarvis/library'

/** Asks the backend once per launch whether a newer urPal is on GitHub. */
export function useUpdate() {
  const [update, setUpdate] = useState<UpdateInfo | null>(null)
  useEffect(() => {
    library<UpdateInfo>('update_check').then(setUpdate).catch(() => {})
  }, [])
  return update
}

/** "Version x is available" under the closed island. Download opens the official Releases page in the browser. */
export function UpdatePopup({ update, visible, side = 'top' }: { update: UpdateInfo | null; visible: boolean; side?: 'top' | 'left' }) {
  const [dismissed, setDismissed] = useState(false)
  if (!update?.newer || !update.latest || dismissed || !visible) return null
  return (
    // An open <dialog> is part of the island's clickable area (see Launcher.cs).
    <dialog open aria-labelledby="update-title"
      className={'pointer-events-auto fixed m-0 w-[340px] border-0 bg-transparent p-0 text-white animate-in fade-in duration-300 ' +
        (side === 'left' ? 'top-[calc(50%+44px)] left-4 slide-in-from-left-2' : 'top-[58px] left-1/2 -translate-x-1/2 slide-in-from-top-2')}>
      <div className="rounded-[22px] border-[1.5px] border-[#ffd166]/40 bg-black p-4 shadow-[0_12px_32px_-8px_rgba(0,0,0,0.6)]">
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#a5adff]/15 text-[#a5adff]">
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
          <button type="button" onClick={() => { void library('open_releases').catch(() => {}); setDismissed(true) }}
            className="flex items-center gap-1.5 rounded-full bg-[#a5adff] px-4 py-2 text-sm font-extrabold text-[#0b0b10] hover:bg-[#c4c9ff] focus-visible:outline-2 focus-visible:outline-white">
            <Download className="size-4" strokeWidth={2.6} aria-hidden="true" /> Download
          </button>
          <button type="button" onClick={() => setDismissed(true)}
            className="rounded-full bg-white/10 px-4 py-2 text-sm font-bold hover:bg-white/20 focus-visible:outline-2 focus-visible:outline-white">
            Later
          </button>
        </div>
        <p className="mt-2.5 text-[11px] font-semibold text-white/50">Opens the Releases page. Run the new Setup to update; your key and history are kept.</p>
      </div>
    </dialog>
  )
}
