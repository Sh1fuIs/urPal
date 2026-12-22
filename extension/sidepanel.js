// urPal's side panel: what each agent does, its approval card, Stop, and a box to ask urPal something.
// Everything here is drawn from elements (never from HTML strings), and every answer goes back through the extension.
const $ = id => document.getElementById(id)
const STATES = { working: 'Working', needs: 'Needs you', done: 'Done', stopped: 'Stopped' }

function part(tag, cls, text) {
  const el = document.createElement(tag)
  if (cls) el.className = cls
  if (text != null) el.textContent = text
  return el
}

function draw({ agents = {}, answer = null }) {
  const list = Object.entries(agents)
  const box = $('agents')
  box.replaceChildren()
  $('idle').hidden = list.length > 0
  $('stop').hidden = !list.some(([, a]) => a.state === 'working' || a.state === 'needs')
  const task = list.map(([, a]) => a.task).find(Boolean)
  $('task').hidden = !task
  $('task').textContent = task || ''
  for (const [window, agent] of list) {
    const card = part('section', 'agent')
    card.style.setProperty('--c', agent.hex || '#ff8c00')
    const head = part('div', 'head')
    head.append(part('span', 'dot'), part('span', '', agent.name), part('span', 'state', STATES[agent.state] || 'Working'))
    const steps = part('ul', 'steps')
    const all = agent.steps || []
    all.forEach((step, n) => {
      const line = part('li', n === all.length - 1 && agent.state !== 'done' ? 'now' : '', step)
      steps.append(line)
    })
    card.append(head, steps)
    if (agent.card) {
      const ok = part('div', 'ok')
      const row = part('div', 'row')
      const skip = part('button', 'skip', 'Skip')
      const go = part('button', 'go', agent.card.confirm || 'Allow')
      skip.addEventListener('click', () => chrome.runtime.sendMessage({ urpal: 'decide', id: agent.card.id, decision: 'cancel' }))
      go.addEventListener('click', () => chrome.runtime.sendMessage({ urpal: 'decide', id: agent.card.id, decision: 'run' }))
      row.append(skip, go)
      ok.append(part('div', 't', agent.card.title), part('div', 'd', agent.card.detail), row)
      card.append(ok)
    }
    const show = part('button', 'show', `Show ${agent.name}'s window →`)
    show.addEventListener('click', () => chrome.runtime.sendMessage({ urpal: 'show', window: Number(window) }))
    card.append(show)
    box.append(card)
  }
  const said = answer && (answer.reply || answer.text)
  $('answer').hidden = !said
  $('answer-text').textContent = said || ''
}

$('stop').addEventListener('click', () => chrome.runtime.sendMessage({ urpal: 'stop' }))
$('ask').addEventListener('submit', event => {
  event.preventDefault()
  const text = $('ask-text').value.trim()
  if (!text) return
  chrome.runtime.sendMessage({ urpal: 'ask', text })
  $('ask-text').value = ''
})

chrome.storage.session.get(['agents', 'answer']).then(draw)
chrome.storage.onChanged.addListener((_, area) => {
  if (area === 'session') chrome.storage.session.get(['agents', 'answer']).then(draw)
})
