import { useId, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** The "~" in ur~Pal: a soft wave in the island's blue-to-pink rim colours, sized to the text around it. */
export function Tilde({ className }: { className?: string }) {
  const id = useId().replace(/:/g, '')
  return (
    <svg viewBox="0 0 26 12" className={cn('urpal-tilde', className)} aria-hidden="true">
      <defs>
        <linearGradient id={`${id}wave`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#56b0ff" />
          <stop offset="1" stopColor="#ff5680" />
        </linearGradient>
      </defs>
      <path d="M2.5 8.2C5.2 3.4 8.6 3 12.4 5.8s7.6 3.1 11.1-1.9" fill="none" stroke={`url(#${id}wave)`}
        strokeWidth="3.1" strokeLinecap="round" />
    </svg>
  )
}

/** The name as it's drawn everywhere: ur, the wave, Pal. Screen readers hear "urPal". */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn('whitespace-nowrap', className)}>
      <span aria-hidden="true">ur<Tilde />Pal</span>
      <span className="sr-only">urPal</span>
    </span>
  )
}

/** Text from anywhere (the backend, an error) with every "urPal" or "ur~Pal" drawn as the wordmark. */
export function Branded({ text }: { text: string }): ReactNode {
  if (!/ur~?Pal/.test(text)) return text
  return text.split(/(ur~?Pal)/).map((part, index) => index % 2 ? <Wordmark key={index} /> : part)
}
