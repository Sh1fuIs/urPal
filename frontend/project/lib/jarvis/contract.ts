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

/** A PowerShell command or Python script that waits for the user to click Run. */
export type Approval = {
  id: string
  shell: 'powershell' | 'python'
  code: string
  explanation: string
  decision?: 'run' | 'cancel' | 'timeout'
}

export type JarvisEvent =
  | { type: 'approval'; id: string; shell: Approval['shell']; code: string; explanation: string }
  | { type: 'approval_result'; id: string; decision: NonNullable<Approval['decision']> }
  | { type: 'status'; label: string; help?: SkipHelp }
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


