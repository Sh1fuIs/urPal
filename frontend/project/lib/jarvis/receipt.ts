import { inWords } from './did'
import { AGENTS } from './fish'
import { postToLauncher } from './launcher'
import { library, type Done } from './library'
import { FAST_LOOK, type FastLook } from './looks'
import { prefValue } from './prefs'

/** The list of finished tasks is written in the background (past_tasks.py): when it's looked for there, after the end. */
const LOOK_MS = [120, 500, 1500]
const LETTERS = 90  // of a line and of the request: more than it has room for
const line = (text: string) => text.replace(/\s+/g, ' ').trim().slice(0, LETTERS)

/** What the receipt on the screen (Receipt.cs) is told: the request, each step once it's finished, and whether the whole can be taken back. In voice mode one task follows the other. */
class Receipt {
  private words = ''
  private since = 0       // when they asked
  private turn = -1       // which of the spoken requests
  private voice = false
  private steps = 0       // told so far
  private over = true
  private well = false    // it was done
  private answer = ''
  private task: Done | null = null  // what its Undo takes back

  /** A new request. Spoken ones come bit by bit (heard). */
  began(words: string, voice: boolean) {
    Object.assign(this, { words, voice, since: Date.now(), turn: -1, steps: 0, over: false, answer: '', task: null })
  }

  /** What was heard so far. Said while a task goes on, it belongs to that one. */
  heard(words: string, turn: number) {
    if (this.steps && !this.over) return
    if (this.over || turn !== this.turn) Object.assign(this, { since: Date.now(), turn, steps: 0, over: false, answer: '' })
    this.words = words
  }

  did(step: string, who?: number) {
    if (!this.steps) postToLauncher(`buddy asked ${Date.now() - this.since} ${line(this.words)}`)
    this.steps += 1
    const colours = AGENTS[prefValue(FAST_LOOK) as FastLook] ?? AGENTS.sunset
    postToLauncher(`buddy did ${who === undefined ? '-' : colours[who % 2].slice(1)} ${line(inWords(step))}`)
  }

  /** The task is over, as "buddy act done|over" has told the receipt, and what was said about it: one comes before the other. */
  ended(well: boolean) {
    Object.assign(this, { over: true, well })
    if (this.answer) void this.offer()
  }
  said(answer: string) {
    this.answer = answer
    if (this.over) void this.offer()
  }

  /** An Undo on it, when the list says that there is one. What only urPal can take back, in the app itself, needs voice mode to be off. */
  private async offer() {
    const { answer, since, voice } = this
    if (this.steps < 2 || !this.well) return
    for (const after of LOOK_MS) {
      await new Promise(done => window.setTimeout(done, after))
      if (since !== this.since) return  // they asked for something else
      const last = await library<{ tasks: Done[] }>('tasks', { most: 1 }).then(got => got.tasks[0]).catch(() => undefined)
      if (since !== this.since) return
      if (!last || last.when * 1000 < since - 1000 || last.answer.trim() !== answer.trim()) continue
      if (last.undo === 'now' || last.undo === 'ask' && !voice) {
        this.task = last
        postToLauncher('buddy undo')
      }
      return
    }
  }

  /** Its Undo was pressed: what came of it, to say. ask: for what only urPal can take back; that's a task of its own. */
  async undo(ask: (prompt: string, undo: number) => void) {
    const task = this.task
    this.task = null
    if (task?.undo === 'ask') {
      ask(undoing(task), task.id)
      return ''
    }
    const came = await (task ? library<{ ok: boolean; said: string }>('undo_task', { id: task.id }) : Promise.reject())
      .catch(() => ({ ok: false, said: 'That didn’t work. There’s an Undo in urPal’s window too.' }))
    postToLauncher(`buddy undone ${came.ok ? 'yes' : 'no'}`)
    return came.said
  }
}

/** The request for an Undo that urPal does in the app. */
export const undoing = (task: Done) => `Undo: ${(task.request || task.answer).slice(0, 300)}`

export const receipt = new Receipt()
