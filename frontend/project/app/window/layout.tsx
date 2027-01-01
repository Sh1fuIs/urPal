import type { Metadata, Viewport } from 'next'
import './window.css'

export const metadata: Metadata = { title: 'urPal' }
export const viewport: Viewport = { colorScheme: 'dark', themeColor: 'black' }

export default function WindowLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children
}
