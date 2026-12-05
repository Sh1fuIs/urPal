import { Bungee } from 'next/font/google'

const bungee = Bungee({ subsets: ['latin'], weight: '400' })

const idleFontClassName = bungee.className

export type IdlePhrase = {
  text: string
  fontClassName: string
}

export const IDLE_PHRASE_INTERVAL_MS = 7000

export const IDLE_PHRASES: IdlePhrase[] = [
  { text: 'Jarvis', fontClassName: idleFontClassName },
  { text: 'At your service', fontClassName: idleFontClassName },
  { text: 'Hello, sir', fontClassName: idleFontClassName },
  { text: 'Ready when you are', fontClassName: idleFontClassName },
  { text: 'Online and listening', fontClassName: idleFontClassName },
  { text: 'Good to see you', fontClassName: idleFontClassName },
  { text: 'How can I help?', fontClassName: idleFontClassName },
  { text: 'All systems nominal', fontClassName: idleFontClassName },
  { text: 'Standing by', fontClassName: idleFontClassName },
  { text: 'What shall we build?', fontClassName: idleFontClassName },
  { text: 'Systems armed', fontClassName: idleFontClassName },
  { text: 'Awaiting orders', fontClassName: idleFontClassName },
  { text: 'Hi there, sir', fontClassName: idleFontClassName },
  { text: 'Core online', fontClassName: idleFontClassName },
  { text: 'Listening now', fontClassName: idleFontClassName },
]
