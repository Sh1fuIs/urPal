'use client'

import { useEffect, useState } from 'react'
import { library, type Quota } from './library'

/** Gemini requests left today, as a percentage of the day's estimate. */
export function quotaLeft(quota: Quota) {
  return Math.max(0, Math.round(100 * (1 - quota.requests / Math.max(1, quota.estimate))))
}

export function quotaTitle(quota: Quota) {
  return `About ${quota.requests} of ~${quota.estimate} free requests used today · resets ${quota.resets}`
}

export function useQuota(refreshKey: unknown) {
  const [quota, setQuota] = useState<Quota | null>(null)
  useEffect(() => {
    let live = true
    library<Quota>('quota').then(q => { if (live) setQuota(q) }).catch(() => {})
    return () => { live = false }
  }, [refreshKey])
  return quota
}
