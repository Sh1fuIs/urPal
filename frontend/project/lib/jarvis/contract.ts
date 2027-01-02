/*
 * Backend contract shared with the urPal backend.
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
 * Anything urPal won't do without a click: a command or script to run, or a message to send.
 * `title` labels the details (e.g. "PowerShell command", "WhatsApp to +91…"); `confirm` is the button text.
 */
/** One file on the file-change sheet. `old`/`new` are the texts to show (cut short when `*_cut`). */
export type FileChange = {
  id: number
  action: 'create' | 'edit' | 'delete'
  path: string
  name: string
  folder: string
  /** Short folder for the sheet, e.g. "Desktop / Notes". */
  place: string
  size: number
  old?: string
  new?: string
  old_cut?: boolean
  new_cut?: boolean
}

export type Approval = {
  id: string
  action: string
  title: string
  detail: string
  explanation: string
  confirm: string
  /** For action 'files': every change, shown on the sheet. */
  changes?: FileChange[]
  /** A risky command: what it does, in a few words ("Deletes files or settings"), shown as a red label. */
  risk?: string
  /** Voice mode listens: a spoken yes or no answers it too (a risky one: only the no). */
  voice?: boolean
  /** Only a click says yes to it, though voice mode is on: the user's choice in the main window. */
  click?: boolean
  /** It sends, pays or deletes, and can't be called back: only a click says yes, no voice and no shortcut. */
  final?: boolean
  /** Voice mode: what was heard for this card and couldn't answer it, with what to do. */
  heard?: string
  /** A command card can offer to trust the one folder the command works in (its full path). */
  trust_folder?: string
  /** For applied file changes: the id the Undo button sends to /undo. */
  undo?: string
  decision?: 'run' | 'cancel' | 'timeout'
}

export type JarvisEvent =
  | ({ type: 'approval' } & Omit<Approval, 'decision' | 'heard'>)
  | { type: 'approval_heard'; id: string; text: string }
  | { type: 'approval_result'; id: string; decision: NonNullable<Approval['decision']> }
  /** File changes were applied and can be undone. `approval` is the card they came from ('' on Autopilot). */
  | { type: 'undo'; id: string; approval: string; title: string; explanation: string; changes?: FileChange[] }
  /** agents: how many work side by side from here on (0: one does it all after all). joined: they're done, their answer is being put together. */
  | { type: 'status'; label: string; help?: SkipHelp; agents?: number; joined?: boolean }
  | { type: 'step'; tool: string; target?: string }
  /** Voice mode: what urPal has heard of the current spoken task (turn counts the tasks). caption: only what was said
   *  last, for the live subtitles (a follow-up starts a new one). */
  | { type: 'heard'; text: string; turn?: number; caption?: string; faint?: boolean }
  /** Voice mode: what they're saying right now, before it's said to the end. The next 'heard' takes its place. */
  | { type: 'hearing'; text: string }
  /** Voice mode: how loud the microphone is, 0.0 to 4.0, for the water (koi-pond.ts). */
  | { type: 'level'; value: number }
  /** Voice mode: the user begins to speak after an answer; their words come only when they've said them. */
  | { type: 'speaking' }
  /** Voice mode: urPal's answer to a spoken task; it keeps listening after it. done: the task was done, as far as urPal could check. */
  | { type: 'said'; text: string; done?: boolean }
  /** Pal says something in the middle of a task (a slow connection, one agent instead of two), in its answer's bubble. */
  | { type: 'talk'; text: string }
  /** Where urPal is about to act on screen (screen pixels), for the buddy cursor. No x/y: only the label changes. act: what it does
   *  there ('type' goes on until the next one), for the cursor's shape; done, over: the task ends, done or not. */
  | { type: 'pointer'; label: string; x?: number; y?: number; act?: 'tap' | 'type' | 'typed' | 'done' | 'over' }
  /** A step is done, as the record of a task has it (did.ts makes plain words of it). who: which of two agents did it. */
  | { type: 'did'; step: string; who?: number }
  | { type: 'answered'; id: string }
  | { type: 'answer_saved'; id: string }
  | { type: 'reply'; text: string }
  | { type: 'done'; label?: string; completed?: boolean }
  | { type: 'error'; message: string }
  /** urPal was slow: suggest a key check-up (see key-checkup.tsx). */

export type JarvisMessage = {
  approval?: Approval
  help?: SkipHelp
  id: number
  role: 'user' | 'jarvis' | 'error'
  text: string
  /** When it arrived (ms), for the task card's timer. */
  at?: number
  /** Progress during a task: 'step' is a tool urPal used, 'note' any other status line. Shown in the task card. */
  progress?: 'step' | 'note'
  tool?: string
  target?: string
  /** A step whose text was replaced by the tool's own, more specific status line. */
  merged?: boolean
}

export type JarvisStatus = 'idle' | 'working' | 'done' | 'error'

/** One tool urPal used during the current task, shown as a dot around the collapsed island's app icon. */
export type TaskStep = { tool: string; target: string }


