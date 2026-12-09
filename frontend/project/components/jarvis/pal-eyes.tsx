import type { CSSProperties } from 'react'

export type Mood = 'rest' | 'look-r' | 'look-l' | 'look-up' | 'think' | 'wide' | 'happy' | 'sad' | 'sleepy' | 'star' | 'dizzy'

export const PAL = { accent: '#a5adff', mint: '#6ee7a8', amber: '#ffb454', gold: '#ffd166', red: '#ff7a7a' }

/** urPal's face: two glowing eyes whose shape and colour show what it is doing. */
export function PalEyes({ mood, color = PAL.accent, size = 'sm' }: { mood: Mood; color?: string; size?: 'sm' | 'lg' }) {
  return (
    <span className="pal-eyes" data-mood={mood} data-size={size} style={{ '--c': color } as CSSProperties} aria-hidden="true">
      <span className="pal-eye" />
      <span className="pal-eye" />
    </span>
  )
}
