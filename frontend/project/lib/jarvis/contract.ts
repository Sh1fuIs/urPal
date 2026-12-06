/*
 * Backend contract shared with the Jarvis backend.
 *
 * Request:  POST {JARVIS_BACKEND_URL}/chat  with JSON body { "prompt": string }
 * Response: newline-delimited JSON (one JarvisEvent per line), streamed as work progresses.
 */
export type SkipHelp = {
  reason: string
  preview?: string
  next?: string
  fix?:
    | { kind: 'clarify'; id: string; question: string; savedAnswer?: string }
    | { kind: 'settings'; id: string; label: string }
    | { kind: 'create_tool'; requestId: string }
    | { kind: 'send'; requestId: string; label: string }
    | { kind: 'connection'; id: 'discord_dm'; requestId?: string; label: string }
}

/**
 * Anything Jarvis won't do without a click: a command or script to run, or a message to send.
 * `title` labels the details (e.g. "PowerShell command", "WhatsApp to +91…"); `confirm` is the button text.
 */
export type Approval = {
  id: string
  action: string
  title: string
  detail: string
  explanation: string
  confirm: string
  decision?: 'run' | 'cancel' | 'timeout'
}

export type JarvisEvent =
  | ({ type: 'approval' } & Omit<Approval, 'decision'>)
  | { type: 'approval_result'; id: string; decision: NonNullable<Approval['decision']> }
  | { type: 'status'; label: string; help?: SkipHelp }
  | { type: 'step'; tool: string; target?: string }
  | { type: 'answered'; id: string }
  | { type: 'answer_saved'; id: string }
  | { type: 'reply'; text: string }
  | { type: 'done'; label?: string; completed?: boolean }
  | { type: 'error'; message: string }

export type JarvisMessage = {
  approval?: Approval
  help?: SkipHelp
  id: number
  role: 'user' | 'jarvis' | 'error'
  text: string
}

export type JarvisStatus = 'idle' | 'working' | 'done' | 'error'

/** One tool Jarvis used during the current task, shown as a dot around the collapsed island's app icon. */
export type TaskStep = { tool: string; target: string }


