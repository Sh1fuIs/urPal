'use client'

import { useEffect, useState } from 'react'
import { library } from './library'

type Started = { started: boolean; version?: string; message?: string }

/** "Update now": the backend downloads the new Setup from urPal's GitHub release, checks it, and runs it quietly.
 *  Setup closes urPal, updates it (key, history and settings are kept) and starts it again. */
export function useUpdateNow() {
  const [state, setState] = useState<'idle' | 'working' | 'started' | 'error'>('idle')
  const [message, setMessage] = useState('')
  const [part, setPart] = useState(0)  // of the download, 0 to 100
  useEffect(() => {
    if (state !== 'working') return
    const timer = window.setInterval(() => void library<{ got: number; size: number }>('update_progress').then(({ got, size }) => {
      setPart(size ? 100 * got / size : 0)
      if (got) setMessage(`${Math.round(got / 1e6)} of ${Math.round(size / 1e6)} MB · ${Math.floor(100 * got / size)}%`)
    }).catch(() => {}), 300)
    return () => window.clearInterval(timer)
  }, [state])
  async function start() {
    setPart(0)
    setState('working')
    setMessage('Downloading the new version…')
    try {
      const result = await library<Started>('update_now')
      if (result.started) {
        setState('started')
        setPart(100)
        setMessage(`Installing ${result.version}. urPal closes and comes back in a few seconds.`)
      } else {
        setState('idle')
        setMessage(result.message ?? '')
      }
    } catch (error) {
      setState('error')
      setMessage(error instanceof Error ? error.message : 'The update didn’t start. Try again.')
    }
  }
  return { state, message, start, part }
}
