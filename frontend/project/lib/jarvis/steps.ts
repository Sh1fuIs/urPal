import {
  AppWindow, CirclePlay, Code, Contact, Eye, FileText, Files, Globe, Keyboard, Mail, MessageCircle,
  MousePointerClick, ScrollText, Search, Sparkles, Terminal, type LucideIcon,
} from 'lucide-react'
import type { TaskStep } from './contract'

/** How each tool looks wherever urPal shows its steps: the collapsed island's orbit and the Home task card. */
export type AppLook = { icon: LucideIcon; color: string; label: (target: string) => string }

export const LOOKS: Record<string, AppLook> = {
  whatsapp: { icon: MessageCircle, color: '#4ade80', label: () => 'Working in WhatsApp' },
  gmail: { icon: Mail, color: '#f87171', label: () => 'Working in Gmail' },
  research: { icon: Search, color: '#a5adff', label: () => 'Researching' },
  read_page: { icon: Globe, color: '#60a5fa', label: () => 'Reading a page' },
  web: { icon: Globe, color: '#60a5fa', label: () => 'Opening the browser' },
  youtube: { icon: CirclePlay, color: '#f87171', label: () => 'Checking YouTube' },
  run_powershell: { icon: Terminal, color: '#5eead4', label: () => 'Running a command' },
  run_python: { icon: Code, color: '#facc15', label: () => 'Running a script' },
  type_in_window: { icon: Keyboard, color: '#c4b5fd', label: target => `Typing into ${target || 'a window'}` },
  press_keys: { icon: Keyboard, color: '#c4b5fd', label: target => `Pressing keys in ${target || 'a window'}` },
  click_in_window: { icon: MousePointerClick, color: '#c4b5fd', label: target => `Clicking in ${target || 'a window'}` },
  look_at_window: { icon: Eye, color: '#a5adff', label: target => `Looking at ${target || 'a window'}` },
  scroll_window: { icon: ScrollText, color: '#a5adff', label: target => `Reading ${target || 'a window'}` },
  list_windows: { icon: AppWindow, color: '#a5adff', label: () => 'Checking open windows' },
  open_app: { icon: AppWindow, color: '#5eead4', label: target => `Opening ${target || 'an app'}` },
  create_file: { icon: FileText, color: '#5eead4', label: () => 'Writing a file' },
  change_files: { icon: Files, color: '#ffc46b', label: () => 'Changing files' },
  find_contact: { icon: Contact, color: '#a5adff', label: () => 'Finding a contact' },
  chrome_open: { icon: Globe, color: '#60a5fa', label: target => `Opening ${target || 'a page'} in urPal's tabs` },
  chrome_read: { icon: Eye, color: '#60a5fa', label: () => 'Reading the page in Chrome' },
  chrome_click: { icon: MousePointerClick, color: '#60a5fa', label: target => `Clicking ${target || 'on the page'}` },
  chrome_type: { icon: Keyboard, color: '#60a5fa', label: () => 'Typing on the page' },
  chrome_tabs: { icon: AppWindow, color: '#60a5fa', label: () => 'Checking Chrome tabs' },
  chrome_close: { icon: AppWindow, color: '#60a5fa', label: () => 'Closing a tab' },
  chrome_show: { icon: Eye, color: '#60a5fa', label: () => 'Showing you the page' },
}
export const THINKING: AppLook = { icon: Sparkles, color: '#a5adff', label: () => 'Thinking' }

/** The app a step happens in: messaging tools by name, window tools by the window they target. */
export function lookFor(step?: TaskStep): AppLook {
  if (!step) return THINKING
  const { tool } = step
  const target = step.target.toLowerCase()
  if (tool.includes('whatsapp') || target.includes('whatsapp')) return LOOKS.whatsapp
  if (tool.includes('gmail') || target.includes('gmail')) return LOOKS.gmail
  if (tool.includes('youtube')) return LOOKS.youtube
  if (tool === 'open_url' || tool === 'show_google_results') return LOOKS.web
  return LOOKS[tool] ?? THINKING
}

/** The generic line for a step, until the tool says something more specific. */
export function stepLabel(step: TaskStep) {
  const look = lookFor(step)
  return look === THINKING ? 'Working' : look.label(step.target)
}
