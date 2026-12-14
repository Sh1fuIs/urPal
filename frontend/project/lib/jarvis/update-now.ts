'use client'

import { useState } from 'react'
import { library } from './library'

type Started = { started: boolean; version?: string; message?: string }

/** "Update now": the backend downloads the new Setup from urPal's GitHub release, checks it, and runs it quietly.
 *  Setup closes urPal, updates it (key, history and settings are kept) and starts it again. */
export function useUpdateNow() {
  const [state, setState] = useState<'idle' | 'working' | 'started' | 'error'>('idle')
  const [message, setMessage] = useState('')
  async function start() {
    setState('working')
    setMessage('Downloading the new version…')
    try {
      const result = await library<Started>('update_now')
      if (result.started) {
        setState('started')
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
  return { state, message, start }
}
