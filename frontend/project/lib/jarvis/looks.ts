'use client'

import { useEffect, useState } from 'react'
import { loadPrefs, prefValue, setPrefValue } from './prefs'

/** urPal's colours: on the island, its cursor, the agents' frames and the main window. */
export const FAST_LOOK = 'urpal-fast-look'
export type FastLook = 'citrus' | 'sunset' | 'tangerine' | 'peach'
/** from, to: the main window's own two tones of it. */
export const FAST_LOOKS: { id: FastLook; name: string; swatch: string; from: string; to: string }[] = [
  { id: 'sunset', name: 'Sunset', swatch: 'linear-gradient(90deg,#ff7a30,#ff5478)', from: '#ff7a30', to: '#ff5478' },
  { id: 'citrus', name: 'Citrus pop', swatch: '#ff8c00', from: '#ffa228', to: '#ff8400' },
  { id: 'tangerine', name: 'Tangerine dusk', swatch: 'linear-gradient(90deg,#ff8c00,#ff5e62)', from: '#ff8c00', to: '#ff5e62' },
  { id: 'peach', name: 'Peach pop', swatch: 'linear-gradient(90deg,#ff9628,#ff708c)', from: '#ff9628', to: '#ff708c' },
]
const LOOK_IDS = new Set<string>(FAST_LOOKS.map(look => look.id))

/** The chosen look; Sunset until another is picked. */
export function useFastLook(): [FastLook, (look: FastLook) => void] {
  const [look, setLook] = useState<FastLook>('sunset')
  useEffect(() => {
    const update = () => {
      const saved = prefValue(FAST_LOOK)
      setLook(saved && LOOK_IDS.has(saved) ? saved as FastLook : 'sunset')
    }
    update()
    void loadPrefs()
    window.addEventListener('urpal-prefs', update)
    return () => window.removeEventListener('urpal-prefs', update)
  }, [])
  return [look, (next: FastLook) => setPrefValue(FAST_LOOK, next)]
}
