'use client'

import { useEffect, useRef, useState } from 'react'
import { postToLauncher } from './launcher'
import { loadPrefs, prefValue } from './prefs'

/** Which shortcut keys urPal's window could borrow for the waiting card. */
export type ApprovalKeys = { run: boolean; cancel: boolean }

const NONE: ApprovalKeys = { run: false, cancel: false }

/**
 * Ctrl+Alt+Enter approves and Ctrl+Alt+Backspace cancels the card that's waiting, from any app. urPal never takes
 * focus, so plain Enter would go to the app in front (and could approve a send while you type elsewhere): urPal's
 * window borrows these two keys from Windows only while `active` (a card is waiting and its buttons are awake) and
 * gives them back after. A card that's risky or can't be called back can't be approved with a key, only cancelled: approving it needs a click.
 */
export function useApprovalKeys(active: boolean, clickOnly: boolean, onKey: (decision: 'run' | 'cancel') => void): ApprovalKeys {
  const [keys, setKeys] = useState<ApprovalKeys>(NONE)
  const handler = useRef(onKey)
  useEffect(() => { handler.current = onKey })
  useEffect(() => {
    if (!active) return
    const got = (event: Event) => {
      const detail = String((event as CustomEvent).detail || '')
      setKeys({ run: detail.includes('run'), cancel: detail.includes('cancel') })
    }
    const pressed = (event: Event) => {
      const which = (event as CustomEvent).detail
      if (which === 'cancel') handler.current('cancel')
      else if (which === 'run' && !clickOnly) handler.current('run')
    }
    window.addEventListener('urpal-approval-keys', got)
    window.addEventListener('urpal-approval-key', pressed)
    postToLauncher(clickOnly ? 'keys approval cancel-only' : 'keys approval on')
    return () => {
      window.removeEventListener('urpal-approval-keys', got)
      window.removeEventListener('urpal-approval-key', pressed)
      postToLauncher('keys approval off')
      setKeys(NONE)
    }
  }, [active, clickOnly])
  return keys
}

/** The shortcut chosen for voice mode in the main window, as Windows counts it ("3.77"); nothing: Ctrl+Alt+M. */
export const VOICE_KEY = 'urpal-voice-key'

/** The voice mode shortcut that works on this PC (the chosen one; else Ctrl+Alt+M, or Ctrl+Alt+U when another app owns it), or ''
 *  when none does or urPal isn't running in its own window. */
export function useVoiceKey() {
  const [key, setKey] = useState('')
  useEffect(() => {
    const got = (event: Event) => {
      const detail = String((event as CustomEvent).detail || '')
      if (/^voice:(taken|letter|no)$/.test(detail)) postToLauncher('keys approval voice')  // another app has the chosen one by now: which one works?
      else if (detail.startsWith('voice:')) setKey(detail.slice(6))
    }
    window.addEventListener('urpal-approval-keys', got)
    void loadPrefs().then(() => {
      const chosen = prefValue(VOICE_KEY)
      postToLauncher(chosen ? `keys approval voice ${chosen}` : 'keys approval voice')
    })
    return () => window.removeEventListener('urpal-approval-keys', got)
  }, [])
  return key
}

/** The line under a card's buttons that says which shortcut keys work, or '' when none do. */
export function approvalKeysHint(keys: ApprovalKeys, risky: boolean, clickOnly: boolean): string {
  if (!keys.run && !keys.cancel) return ''
  const parts = [keys.run ? 'Ctrl+Alt+Enter approves' : risky ? 'Risky: approve with a click' : clickOnly ? 'Approve with a click' : '']
  if (keys.cancel) parts.push('Ctrl+Alt+Backspace cancels')
  return parts.filter(Boolean).join(' · ')
}
