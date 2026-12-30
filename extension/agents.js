// urPal's agents in Chrome: each agent's own window, in a tab group of its colour, with a coloured edge and its name on
// the page. Chrome tells urPal the moment a page starts and finishes loading, presses and types inside the agent's own
// page (so two agents work at the same time and the mouse stays free), shows an approval card next to the button, and
// clears it all away when the task ends. Loaded by background.js.
//
// Every mark this puts on a page is aria-hidden and lets the mouse through, so urPal's agents never read or click it, and
// the approval card answers only a real click by the user.

const STATE_KEY = 'agents' // chrome.storage.session: survives this worker sleeping, gone when Chrome closes
let agents = {} // Chrome window id -> { name, hex, colour, group, state, text, steps, card, task }
let answer = null // the side panel's own question to urPal, and its answer
let left = {} // windows the agents left open for the user -> { used }: whether the user has done something in it since
const loaded = chrome.storage.session.get([STATE_KEY, 'answer', 'left']).then(saved => {
  left = saved.left || {}
  agents = saved[STATE_KEY] || {}
  answer = saved.answer || null
})

async function save() {
  await chrome.storage.session.set({ [STATE_KEY]: agents, answer, left })
  badge()
  menus()
}

const STATES = { working: 'working', needs: 'needs you', done: 'done', stopped: 'stopped' }

function agentOf(windowId) {
  return agents[String(windowId)]
}

async function activeTab(windowId) {
  const [tab] = await chrome.tabs.query({ active: true, windowId: Number(windowId) })
  if (!tab) throw new Error("That agent's window is closed.")
  return tab
}

const TOO_LATE = { ok: false, error: 'Too late: urPal did it another way.' }

async function inTab(tabId, func, args = []) {
  const [first] = await chrome.scripting.executeScript({ target: { tabId }, func, args })
  return first && first.result
}

/** The agent's coloured edge and name on every page of its window. A page Chrome won't let urPal script just has none. */
async function markTab(tab) {
  const agent = agentOf(tab.windowId)
  if (!agent) return
  try {
    await inTab(tab.id, pageMark, [agent.name, agent.hex])
  } catch { /* chrome:// pages, the Web Store */ }
}

/** Runs in the page: the edge and the name tag, in a shadow root that the page's styles and readers can't see into. */
function pageMark(name, hex) {
  const ID = 'urpal-agent-mark'
  let host = document.getElementById(ID)
  if (!host) {
    host = document.createElement('div')
    host.id = ID
    host.setAttribute('aria-hidden', 'true')
    host.style.cssText = 'all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483646'
    const root = host.attachShadow({ mode: 'closed' })
    const style = document.createElement('style')
    style.textContent = `
      .edge{position:fixed;inset:0;border-radius:2px;box-shadow:inset 0 0 0 3px var(--c),inset 0 0 26px color-mix(in srgb,var(--c) 45%,transparent)}
      .tag{position:fixed;left:10px;bottom:10px;display:flex;align-items:center;gap:6px;padding:4px 10px 4px 7px;border-radius:999px;
        font:600 12px/1.2 "Segoe UI",system-ui,sans-serif;color:#fff;background:var(--c);box-shadow:0 4px 14px rgba(0,0,0,.3);opacity:.92}
      .dot{width:8px;height:8px;border-radius:50%;background:#fff}`
    const edge = document.createElement('div')
    edge.className = 'edge'
    const tag = document.createElement('div')
    tag.className = 'tag'
    const dot = document.createElement('span')
    dot.className = 'dot'
    const words = document.createElement('span')
    tag.append(dot, words)
    root.append(style, edge, tag)
    host.words = words
    document.documentElement.appendChild(host)
  }
  host.style.setProperty('--c', hex || '#FF7A30')
  if (host.words) host.words.textContent = name + ' · urPal agent'
  return true
}

/** Runs in the page: every mark, tag and card of urPal's goes. */
function pageClear() {
  for (const el of document.querySelectorAll('#urpal-agent-mark,[data-urpal-card],[data-urpal-found]')) el.remove()
  return true
}

/** The user did something in a window the agents left open: it's theirs now, and urPal never closes it by itself. */
async function usedByUser(windowId) {
  await loaded
  const window = left[String(windowId)]
  if (!window || window.used) return
  window.used = true
  await save()
}

/** Runs in the pages of a window left open, frames too: tells urPal's extension once when the user clicks, types or scrolls. */
function pageWatch() {
  const kinds = ['pointerdown', 'keydown', 'wheel', 'input']
  const stop = () => {
    for (const kind of kinds) removeEventListener(kind, real, true)
    removeEventListener('blur', intoFrame)
  }
  const tell = () => {
    stop()
    try { chrome.runtime.sendMessage({ urpal: 'used' }) } catch { /* the extension was reloaded: it closes nothing then */ }
  }
  const real = event => { if (event.isTrusted) tell() }
  const intoFrame = () => { if (document.activeElement && document.activeElement.tagName === 'IFRAME') tell() } // a frame added later
  for (const kind of kinds) addEventListener(kind, real, { capture: true, passive: true })
  addEventListener('blur', intoFrame)
  return true
}

/** From now on this window is left open for the user. One that can't be watched counts as used: it's never closed. */
async function leaveOpen(id, tabs) {
  left[String(id)] = { used: !tabs.length }
  for (const tab of tabs) {
    try {
      await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: pageWatch })
    } catch { await usedByUser(id) }
  }
}

/** Back from a page that opened in a tab of its own: the tab it was opened from. False when there's none any more. */
async function toOpener(tab) {
  const agent = agentOf(tab.windowId)
  const opener = tab.openerTabId ?? (agent && agent.from && agent.from[String(tab.id)])
  if (opener == null) return false
  try {
    const from = await chrome.tabs.get(opener)
    if (from.windowId !== tab.windowId) return false
    await chrome.tabs.update(from.id, { active: true })
    return true
  } catch { return false } // it was closed
}

const EMPTY_TAB = /^(chrome|edge|brave):\/\/(newtab|new-tab-page)|^about:blank$/

/** One page back; a page with nothing before it goes to the tab it was opened from. The empty tab an address was typed in is no page. */
async function goBack(tab) {
  const agent = agentOf(tab.windowId)
  let went = true
  try { await chrome.tabs.goBack(tab.id) } catch { went = false }
  if (went && agent && agent.typed && agent.typed.includes(tab.id)) {
    for (let i = 0; i < 15; i++) {
      const now = await chrome.tabs.get(tab.id)
      if (EMPTY_TAB.test(now.url || '')) { went = false; await chrome.tabs.goForward(tab.id); break }
      if (now.url !== tab.url) break
      await new Promise(r => setTimeout(r, 20))
    }
  }
  if (went) return { ok: true }
  return await toOpener(tab) ? { ok: true, where: 'opener' } : { ok: true, where: 'nowhere' }
}

const AGENT_COMMANDS = {
  /** Opens an agent's window at its place, in a tab group of its colour. */
  async agent_open({ url, name, hex, colour, left, top, width, height, task, until, blank }) {
    await loaded
    if (!/^https?:\/\//i.test(String(url || ''))) return { ok: false, error: 'Only http and https pages can be opened.' }
    const shape = {}
    for (const [k, v] of Object.entries({ left, top, width, height })) if (Number.isFinite(v)) shape[k] = Math.round(v)
    const page = blank ? {} : { url } // blank: urPal types the address in, for the user to see
    let win
    try {
      win = await chrome.windows.create({ ...page, focused: true, type: 'normal', ...shape })
    } catch (error) { // bounds Chrome won't take (display scaling, a screen to the left): open it, then move it as near as it can
      win = await chrome.windows.create({ ...page, focused: true, type: 'normal' })
      try { await chrome.windows.update(win.id, { state: 'normal', ...shape }) } catch { /* it stays where Chrome put it */ }
    }
    if (Number.isFinite(until) && Date.now() > until) { // urPal stopped waiting and opened it the old way: no second window
      try { await chrome.windows.remove(win.id) } catch { }
      return { ok: false, error: 'Too late: urPal opened it another way.' }
    }
    const tab = win.tabs && win.tabs[0]
    let group = null
    if (tab) {
      group = await chrome.tabs.group({ tabIds: [tab.id], createProperties: { windowId: win.id } })
      await chrome.tabGroups.update(group, { title: `${name} · ${STATES.working}`, color: colour || 'orange', collapsed: false })
    }
    agents[String(win.id)] = { name: String(name || 'Agent'), hex: String(hex || '#FF7A30'), colour: colour || 'orange', group,
      state: 'working', text: '', steps: [], card: null, task: String(task || ''),
      from: {}, typed: blank && tab ? [tab.id] : [] }
    await save()
    return { ok: true, window: win.id, tab: tab ? tab.id : null, blank: !!blank }
  },

  /** An address in the agent's window, as ctrl+l and typing it would. Returns as soon as Chrome has it: the load is told. */
  async go({ window, url, by }) {
    if (!/^https?:\/\//i.test(String(url || ''))) return { ok: false, error: 'Only http and https pages can be opened.' }
    const tab = await activeTab(window)
    if (by && Date.now() > by) return TOO_LATE
    await chrome.tabs.update(tab.id, { url })
    return { ok: true }
  },

  /** A new tab in the agent's window and group, as ctrl+t and the address would. */
  async new_tab({ window, url, blank, by }) {
    await loaded
    if (!/^https?:\/\//i.test(String(url || ''))) return { ok: false, error: 'Only http and https pages can be opened.' }
    const [before] = await chrome.tabs.query({ active: true, windowId: Number(window) })
    if (by && Date.now() > by) return TOO_LATE
    const tab = await chrome.tabs.create({ windowId: Number(window), ...(blank ? {} : { url }), active: true })
    const agent = agentOf(window)
    if (agent) {
      if (before) agent.from = { ...agent.from, [String(tab.id)]: before.id }
      if (blank) agent.typed = [...(agent.typed || []), tab.id]
      await save()
    }
    if (agent && agent.group != null) {
      try { await chrome.tabs.group({ tabIds: [tab.id], groupId: agent.group }) } catch { /* the group closed */ }
    }
    return { ok: true, tab: tab.id, blank: !!blank }
  },

  /** Chrome's own keys, done without the keyboard: back, forward, reload, the next or the previous tab. */
  async page_key({ window, key, by }) {
    const tab = await activeTab(window)
    if (by && Date.now() > by) return TOO_LATE
    if (key === 'back') return goBack(tab)
    else if (key === 'forward') await chrome.tabs.goForward(tab.id)
    else if (key === 'reload') await chrome.tabs.reload(tab.id)
    else if (key === 'next_tab' || key === 'previous_tab') {
      const all = (await chrome.tabs.query({ windowId: Number(window) })).sort((a, b) => a.index - b.index)
      const at = all.findIndex(t => t.id === tab.id)
      const next = all[(at + (key === 'next_tab' ? 1 : all.length - 1)) % all.length]
      await chrome.tabs.update(next.id, { active: true })
    } else return { ok: false, error: 'Unknown key' }
    return { ok: true }
  },

  /** The words on the page, the place asked for shown and selected, with the agent's tag beside it (as ctrl+f would). */
  async find({ window, text, which, name, hex }) {
    const tab = await activeTab(window)
    return inTab(tab.id, pageFind, [String(text || ''), Number(which) || 1, String(name || ''), String(hex || '')])
  },

  async press_at({ window, x, y, vw, vh, name, double, by }) {
    const tab = await activeTab(window)
    return inTab(tab.id, pagePress, [x, y, vw, vh, String(name || ''), !!double, by || 0])
  },

  async focus_at({ window, x, y, vw, vh }) {
    const tab = await activeTab(window)
    return inTab(tab.id, pageFocus, [x, y, vw, vh])
  },

  async type_in({ window, text, replace, look, by }) {
    const tab = await activeTab(window)
    return inTab(tab.id, pageType, [String(text || ''), !!replace, !!look, by || 0])
  },

  /** The approval card, next to the button, in the agent's own window. */
  async card({ window, id, title, detail, confirm, name, hex, x, y, vw, vh }) {
    await loaded
    const agent = agentOf(window)
    if (agent) {
      agent.card = { id, title, detail, confirm }
      agent.state = 'needs'
      await groupTitle(window)
      await save()
    }
    const tab = await activeTab(window)
    try {
      await inTab(tab.id, pageCard, [String(id), String(title || ''), String(detail || ''), String(confirm || 'Allow'),
        String(name || ''), String(hex || '#FF7A30'), x ?? null, y ?? null, vw ?? null, vh ?? null])
    } catch { /* a page that can't show it: the island and the side panel still ask */ }
    return { ok: true }
  },

  async card_close({ window, id }) {
    await loaded
    const agent = agentOf(window)
    if (agent && agent.card && agent.card.id === id) {
      agent.card = null
      if (agent.state === 'needs') agent.state = 'working'
      await groupTitle(window)
      await save()
    }
    for (const tab of await chrome.tabs.query({ windowId: Number(window) })) {
      try { await inTab(tab.id, cardId => { document.querySelectorAll(`[data-urpal-card="${CSS.escape(cardId)}"]`).forEach(el => el.remove()); return true }, [String(id)]) } catch { }
    }
    return { ok: true }
  },

  /** What an agent is doing: its group's name, the badge, the side panel, and a notification when it's done first. */
  async agent_status({ window, state, text }) {
    await loaded
    const agent = agentOf(window)
    if (!agent) return { ok: false }
    if (STATES[state]) agent.state = state
    if (text && text !== agent.text) {
      agent.text = text
      agent.steps = [...(agent.steps || []), text].slice(-8)
    }
    await groupTitle(window)
    await save()
    const others = Object.values(agents).filter(a => a !== agent && (a.state === 'working' || a.state === 'needs'))
    if (state === 'done' && others.length) {
      chrome.notifications.create('done-' + window, {
        type: 'basic', iconUrl: 'icon.png', title: `${agent.name} is done`, message: (text || '').slice(0, 200) || 'Its part is finished.',
        buttons: [{ title: `Show ${agent.name}` }, { title: 'Dismiss' }], priority: 0,
      })
    }
    return { ok: true }
  },

  /** The task is over: marks, tags, cards, groups, the badge and the notifications go. The windows stay open, unless close
   * says otherwise. leave: until the agents next start (close_left), or for good once the user has used one. */
  async agent_done({ windows, close, leave }) {
    await loaded
    for (const window of windows || []) {
      const id = Number(window)
      let tabs = []
      try { tabs = await chrome.tabs.query({ windowId: id }) } catch { }
      const agent = agentOf(id)
      for (const handed of (agent && agent.handed) || []) { // the user's own tab, handed to the agent: back in a window
        try { await chrome.windows.create({ tabId: handed, focused: false }) } catch { /* closed meanwhile */ }
        tabs = tabs.filter(t => t.id !== handed)
      }
      if (close) {
        try { await chrome.windows.remove(id) } catch { /* the user closed it */ }
      } else {
        for (const tab of tabs) {
          try { await inTab(tab.id, pageClear) } catch { }
        }
        try { if (tabs.length) await chrome.tabs.ungroup(tabs.map(t => t.id)) } catch { }
      }
      chrome.notifications.clear('done-' + id)
      delete agents[String(id)]
      if (leave && !close) await leaveOpen(id, tabs)
    }
    await save()
    return { ok: true }
  },

  /** The agents start on a new request: the windows they left open last time close, except the ones the user has used since
   * and those in spare (the new request starts there). */
  async close_left({ spare }) {
    await loaded
    const closing = Object.keys(left).filter(id => !left[id].used && !(spare || []).map(String).includes(id))
    left = {}
    await save()
    for (const id of closing) {
      try { await chrome.windows.remove(Number(id)) } catch { /* the user closed it */ }
    }
    return { ok: true, closed: closing.length }
  },

  /** The side panel's own question to urPal: how it's going, then its answer. */
  async answer({ state, text }) {
    await loaded
    if (state === 'working' && answer && answer.state === 'done') answer = null // a new question
    answer = { state: state === 'reply' ? (answer && answer.state) || 'working' : state, text: state === 'reply' ? (answer && answer.text) || '' : text,
      reply: state === 'reply' ? text : (answer && answer.reply) || '' }
    await save()
    return { ok: true }
  },
}

async function groupTitle(window) {
  const agent = agentOf(window)
  if (!agent || agent.group == null) return
  try {
    await chrome.tabGroups.update(agent.group, { title: `${agent.name} · ${STATES[agent.state] || STATES.working}` })
  } catch { /* the group closed */ }
}

/** The toolbar button: "!" while an agent needs the user, else how many agents work. */
function badge() {
  const list = Object.values(agents)
  const needs = list.find(a => a.state === 'needs')
  const working = list.filter(a => a.state === 'working' || a.state === 'needs')
  chrome.action.setBadgeText({ text: needs ? '!' : working.length ? String(working.length) : '' })
  const colour = (needs || working[0] || {}).hex
  if (colour) chrome.action.setBadgeBackgroundColor({ color: colour })
}

// ---------- in the page ----------

/** Runs in the page: the place of the words, shown and selected, with "Found by Orange" beside it. */
function pageFind(words, which, name, hex) {
  document.querySelectorAll('[data-urpal-found]').forEach(el => el.remove())
  const parts = words.trim().split(/\s+/).filter(Boolean).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  if (!parts.length) return { ok: false }
  const walker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const el = node.parentElement
      if (!el || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(el.tagName)) return NodeFilter.FILTER_REJECT
      return node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP
    },
  })
  const nodes = []
  let all = ''
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    nodes.push([node, all.length])
    all += node.nodeValue + ' '
  }
  // A shop draws the sign and the price as two pieces: with or without a space between them it's the same price.
  const looked = parts.join('\\s+').replace(/(\\\$|[\u20ac\u00a3\u00a5\u20b9])(?=\d)/g, '$1\\s*')
  let places = [...all.matchAll(new RegExp(looked, 'gi'))]
  if (places.length < 300) places = places.filter(p => { // hidden words aren't a place to show
    let i = nodes.length - 1
    while (i > 0 && nodes[i][1] > p.index) i--
    const el = nodes[i][0].parentElement
    return !el.checkVisibility || el.checkVisibility()
  })
  if (!places.length) return { ok: true, count: 0 }
  const place = places[Math.min(Math.max(which, 1), places.length) - 1]
  const at = index => {
    let i = nodes.length - 1
    while (i > 0 && nodes[i][1] > index) i--
    return [nodes[i][0], Math.min(index - nodes[i][1], nodes[i][0].nodeValue.length)]
  }
  const range = document.createRange()
  range.setStart(...at(place.index))
  range.setEnd(...at(place.index + place[0].length))
  const el = range.startContainer.parentElement
  if (el) el.scrollIntoView({ block: 'center', inline: 'nearest' })
  const selection = getSelection()
  selection.removeAllRanges()
  selection.addRange(range)
  if (name) {
    const box = range.getBoundingClientRect()
    const tag = document.createElement('div')
    tag.setAttribute('data-urpal-found', '')
    tag.setAttribute('aria-hidden', 'true')
    tag.textContent = 'Found by ' + name
    const right = box.right + 8 + 140 < innerWidth
    tag.style.cssText = `all:initial;position:fixed;z-index:2147483646;pointer-events:none;top:${Math.max(4, box.top + box.height / 2 - 11)}px;` +
      `${right ? 'left:' + (box.right + 8) : 'left:' + Math.max(4, box.left - 148)}px;font:600 11.5px/1 "Segoe UI",system-ui,sans-serif;` +
      `color:#fff;background:${hex || '#FF7A30'};padding:5px 9px;border-radius:999px;box-shadow:0 4px 12px rgba(0,0,0,.25);transition:opacity .4s`
    document.documentElement.appendChild(tag)
    setTimeout(() => { tag.style.opacity = '0' }, 2600)
    setTimeout(() => tag.remove(), 3100)
  }
  return { ok: true, count: places.length }
}

/** Runs in the page: what is at a spot, through shadow roots; null on a frame from another site. */
function pageAt(x, y, vw) {
  const scale = vw ? innerWidth / vw : 1 / devicePixelRatio
  const cx = x * scale, cy = y * scale
  let el = document.elementFromPoint(cx, cy)
  while (el && el.shadowRoot) {
    const inner = el.shadowRoot.elementFromPoint(cx, cy)
    if (!inner || inner === el) break
    el = inner
  }
  return { el, cx, cy }
}

/** Runs in the page: presses the thing at a spot, only when it is what urPal meant to press. */
function pagePress(x, y, vw, vh, name, double, by) {
  if (by && Date.now() > by) return { ok: false } // the page was slow to let this run, and urPal used the mouse meanwhile
  const { el, cx, cy } = pageAt(x, y, vw)
  if (!el || el.tagName === 'IFRAME' || el.tagName === 'FRAME' || el.closest('[data-urpal-card],#urpal-agent-mark')) return { ok: false }
  // Only a real click opens these: a file picker, a drop-down, a date or colour picker.
  if (el.closest('select,option,input[type=file],input[type=color],input[type=date],input[type=datetime-local],input[type=month],input[type=time],input[type=week]')) {
    return { ok: false }
  }
  const plain = text => String(text || '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
  const wanted = plain(name).split(' ').filter(w => w && !['the', 'a', 'an', 'button', 'link', 'icon', 'tab'].includes(w))
  const said = []
  for (let at = el, n = 0; at && n < 6; at = at.parentElement, n++) {
    said.push(at.getAttribute && (at.getAttribute('aria-label') || at.getAttribute('title') || at.getAttribute('alt') || at.getAttribute('placeholder')))
    if (n < 4) said.push(at.innerText && at.innerText.length < 400 ? at.innerText : '', at.value)
  }
  const words = new Set(plain(said.join(' ')).split(' '))
  const hits = wanted.filter(w => words.has(w)).length
  if (!wanted.length || hits * 2 < wanted.length) return { ok: false, reason: 'not what was named' }
  const at = { bubbles: true, cancelable: true, composed: true, view: window, clientX: cx, clientY: cy, button: 0 }
  const once = detail => {
    el.dispatchEvent(new PointerEvent('pointerdown', { ...at, detail, buttons: 1, pointerType: 'mouse', isPrimary: true }))
    el.dispatchEvent(new MouseEvent('mousedown', { ...at, detail, buttons: 1 }))
    const focusable = el.closest('a[href],button,input,textarea,select,[tabindex],[contenteditable=""],[contenteditable=true]')
    if (focusable && focusable.focus) focusable.focus({ preventScroll: true })
    el.dispatchEvent(new PointerEvent('pointerup', { ...at, detail, pointerType: 'mouse', isPrimary: true }))
    el.dispatchEvent(new MouseEvent('mouseup', { ...at, detail }))
    el.dispatchEvent(new MouseEvent('click', { ...at, detail }))
  }
  once(1)
  if (double) {
    once(2)
    el.dispatchEvent(new MouseEvent('dblclick', { ...at, detail: 2 }))
  }
  const label = (el.closest('a,button,[role]') || el)
  return { ok: true, what: String(label.getAttribute('aria-label') || label.innerText || name).trim().replace(/\s+/g, ' ').slice(0, 60) }
}

/** Runs in the page: the cursor into the text box at a spot (left where it is when the box has it already). */
function pageFocus(x, y, vw, vh) {
  const { el, cx, cy } = pageAt(x, y, vw)
  if (!el || el.tagName === 'IFRAME' || el.closest('[data-urpal-card],#urpal-agent-mark')) return { ok: false }
  const TEXT = 'input:not([type]),input[type=text],input[type=search],input[type=email],input[type=url],input[type=tel],' +
    'input[type=number],input[type=password],textarea,[contenteditable=""],[contenteditable=true],[role=textbox],[role=searchbox],[role=combobox]'
  const box = el.closest(TEXT) || (el.querySelector && el.querySelector(TEXT))
  if (!box) return { ok: false }
  let active = document.activeElement
  while (active && active.shadowRoot && active.shadowRoot.activeElement) active = active.shadowRoot.activeElement
  if (active === box) return { ok: true, already: true }
  const at = { bubbles: true, cancelable: true, composed: true, view: window, clientX: cx, clientY: cy, button: 0 }
  box.dispatchEvent(new PointerEvent('pointerdown', { ...at, buttons: 1, pointerType: 'mouse', isPrimary: true }))
  box.dispatchEvent(new MouseEvent('mousedown', { ...at, buttons: 1 }))
  box.focus({ preventScroll: true })
  box.dispatchEvent(new PointerEvent('pointerup', { ...at, pointerType: 'mouse', isPrimary: true }))
  box.dispatchEvent(new MouseEvent('mouseup', at))
  box.dispatchEvent(new MouseEvent('click', at))
  try {
    if (typeof box.setSelectionRange === 'function' && typeof box.value === 'string') box.setSelectionRange(box.value.length, box.value.length)
  } catch { /* number boxes have no caret */ }
  let now = document.activeElement
  while (now && now.shadowRoot && now.shadowRoot.activeElement) now = now.shadowRoot.activeElement
  return { ok: now === box || box.contains(now) }
}

/** Runs in the page: types into the box that has the cursor, as the user's typing would (sites built with React notice it). */
async function pageType(text, replace, look, by) {
  if (by && Date.now() > by) return { ok: false }
  let el = document.activeElement
  let doc = document
  for (;;) {
    if (el && el.shadowRoot && el.shadowRoot.activeElement) { el = el.shadowRoot.activeElement; continue }
    if (el && el.tagName === 'IFRAME') {
      try { doc = el.contentDocument; el = doc.activeElement; continue } catch { return { no_box: true } }
    }
    break
  }
  if (!el || el === doc.body) return { no_box: true }
  if (el.type === 'password') return { password: true }
  const field = el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && /^(text|search|email|url|tel|number|)$/.test(el.type || ''))
  if (!field && !el.isContentEditable) return { no_box: true }
  if (look) {
    // Something in it already (a draft): nothing is typed, urPal decides. All of it selected: typing replaces it anyway.
    const held = field ? el.value : el.innerText
    const picked = field
      ? el.selectionStart === 0 && el.selectionEnd === el.value.length
      : doc.getSelection().toString().trim() === held.trim()
    if (held.trim() && !picked) return { ok: false, held: held.slice(0, 5000), one_line: el.tagName === 'INPUT' }
  }
  const all = () => {
    if (field) return el.select()
    const range = doc.createRange()
    range.selectNodeContents(el)
    const selection = doc.getSelection()
    selection.removeAllRanges()
    selection.addRange(range)
  }
  const put = words => { // words at the cursor, in place of what's selected
    if (doc.execCommand(words ? 'insertText' : 'delete', false, words)) return true
    if (!field) return false
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
    const start = el.selectionStart ?? el.value.length
    const end = el.selectionEnd ?? el.value.length
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, el.value.slice(0, start) + words + el.value.slice(end))
    try { el.setSelectionRange(start + words.length, start + words.length) } catch { /* an email box has no cursor to set */ }
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: words ? 'insertText' : 'deleteContentBackward', data: words || null }))
    return true
  }
  const plain = value => String(value || '').replace(/\s+/g, ' ').trim()
  const now = () => field ? el.value : el.innerText
  const there = () => plain(now()).includes(plain(text).slice(0, 200))
  // A turn of the page's own work: unlike a timer, it isn't slowed on a page nobody sees.
  const soon = () => new Promise(r => { const c = new MessageChannel(); c.port1.onmessage = () => { c.port1.close(); r() }; c.port2.postMessage(0) })
  const until = async (ready, most) => { const end = performance.now() + most; while (!ready() && performance.now() < end) await soon(); return ready() }
  const allNoticed = async () => { // everything selected, and the editor's own code has heard of it: 2 to 4 ms
    let heard = false
    const hears = () => { heard = true }
    doc.addEventListener('selectionchange', hears)
    all()
    await until(() => heard, 100)
    doc.removeEventListener('selectionchange', hears)
    await soon()
  }
  const had = replace ? plain(now()) : ''
  const left = () => { // some of the old text still stands around the new one
    const [whole, mine, old] = [now(), text, had].map(one => plain(one).replace(/[ \u200b-\u200d\u2060]/g, ''))
    const rest = whole.replace(mine, () => '')
    return rest !== whole && (rest.includes(old) || rest.length > 1 && old.includes(rest))
  }
  // The first letters take the old text's place. Not deleted first in a rich editor: WhatsApp's ignores a script's delete and lets go of the selection,
  // and "see you at 5", an old draft, stood behind the new words.
  if (had && field) { all(); put('') } else if (had) await allNoticed()
  // Letter by letter, for the user to see: 0.35 s at most, several at once when there are many. All at once: a long text, a page
  // nobody sees (Chrome slows its clock), and in a rich editor what it would make a list, a link or a menu of.
  const letters = [...text]
  const flows = letters.length > 1 && letters.length <= 1000 && !document.hidden &&
    (field ? !/^(number|email)$/.test(el.type || '') : !/[@#/\\`*_~[\]{}<>()=:|\t\n]|^\s*([-+]|\d+\.)\s/.test(text))
  if (!flows && !put(text)) return { ok: false }
  const began = performance.now()
  const time = Math.min(350, letters.length * 30)
  let sent = 0
  while (flows && sent < letters.length) {
    let front = doc.activeElement
    while (front && front.shadowRoot && front.shadowRoot.activeElement) front = front.shadowRoot.activeElement
    if (front !== el) {
      // The page put another box in this one's place (a search box that opens a bigger one): on in that one when it has the words so far.
      if (field && front && /^(INPUT|TEXTAREA)$/.test(front.tagName) && front.type !== 'password' && front.value === letters.slice(0, sent).join('')) el = front
      else break
    }
    const due = Math.min(letters.length, Math.max(sent + 1, Math.floor((performance.now() - began) / time * letters.length) + 1))
    if (!put(letters.slice(sent, due).join(''))) break
    sent = due
    if (sent < letters.length) await new Promise(r => setTimeout(r, 10))
  }
  if (flows && !sent) return { ok: false }
  if (flows && !there() && field && el.isConnected && (replace || look) && doc.activeElement === el) { all(); put(text) } // it was empty before
  const arrived = field ? there() : await until(there, 250) // a rich editor shows it a moment later
  if (had && !field && left() && !await until(() => !left(), 100)) { // once more, all of it at once; else the real keys do it
    await allNoticed()
    if (!put(text) || !await until(() => there() && !left(), 150)) return { ok: false, kept: true }
  }
  return { ok: true, verified: arrived } // never "failed" with a part typed: it would be typed a second time
}

/** Runs in the page: the approval card beside the spot, turned to the other side near the window's edge. Answers only a
 * real click (never a script's), and goes the moment it's answered. */
function pageCard(id, title, detail, confirm, name, hex, x, y, vw, vh) {
  document.querySelectorAll('[data-urpal-card]').forEach(el => el.remove())
  const host = document.createElement('div')
  host.setAttribute('data-urpal-card', id)
  host.setAttribute('aria-hidden', 'true')
  host.style.cssText = 'all:initial;position:fixed;z-index:2147483647;left:0;top:0'
  const root = host.attachShadow({ mode: 'closed' })
  const style = document.createElement('style')
  style.textContent = `
    .card{width:300px;box-sizing:border-box;padding:14px;border-radius:18px;background:#16110c;color:#fff;
      font:400 13.5px/1.4 "Segoe UI",system-ui,sans-serif;box-shadow:0 18px 40px rgba(0,0,0,.45),0 0 0 1px color-mix(in srgb,var(--c) 55%,transparent)}
    .who{display:flex;align-items:center;gap:7px;font-weight:600;font-size:12.5px;color:var(--c)}
    .dot{width:8px;height:8px;border-radius:50%;background:var(--c)}
    .ttl{margin-top:6px;font-weight:600;font-size:14.5px}
    .det{margin-top:4px;color:rgba(255,255,255,.72)}
    .row{display:flex;gap:8px;justify-content:flex-end;margin-top:12px}
    button{all:unset;cursor:pointer;height:32px;padding:0 15px;border-radius:999px;font-weight:700;font-size:13px;display:flex;align-items:center}
    .skip{background:rgba(255,255,255,.1);color:#fff}
    .go{background:var(--c);color:#1a0d05}
    button:focus-visible{outline:2px solid #fff;outline-offset:2px}`
  const part = (tag, cls, text) => { const d = document.createElement(tag); if (cls) d.className = cls; if (text) d.textContent = text; return d }
  const card = part('div', 'card')
  card.style.setProperty('--c', hex)
  const who = part('div', 'who')
  who.append(part('span', 'dot'), part('span', '', (name ? name + ' ' : '') + 'needs your OK'))
  const skip = part('button', 'skip', 'Skip')
  const go = part('button', 'go', confirm || 'Allow')
  const row = part('div', 'row')
  row.append(skip, go)
  card.append(who, part('div', 'ttl', title), part('div', 'det', detail), row)
  root.append(style, card)
  document.documentElement.appendChild(host)
  const W = 300, H = card.offsetHeight || 150, GAP = 16
  let left = innerWidth - W - GAP, top = GAP
  if (x != null && vw) {
    const scale = innerWidth / vw
    const cx = x * scale, cy = y * scale
    left = cx + GAP + W <= innerWidth - 8 ? cx + GAP : Math.max(8, cx - GAP - W) // turned to the left near the right edge
    top = Math.min(Math.max(8, cy - H / 2), innerHeight - H - 8)
  }
  host.style.left = left + 'px'
  host.style.top = top + 'px'
  const answer = decision => event => {
    if (!event.isTrusted) return // a page's script can't answer for the user
    host.remove()
    chrome.runtime.sendMessage({ urpal: 'decide', id, decision })
  }
  go.addEventListener('click', answer('run'))
  skip.addEventListener('click', answer('cancel'))
  return true
}

// ---------- Chrome's own signals ----------

chrome.tabs.onUpdated.addListener(async (tabId, change, tab) => {
  await loaded
  if (change.url) await usedByUser(tab.windowId)
  if (!change.status || !agentOf(tab.windowId)) return
  if (tab.active) tell('page', { window: tab.windowId, tab: tabId, status: change.status, url: tab.pendingUrl || tab.url || '' })
  if (change.status === 'complete') markTab(tab)
})

chrome.tabs.onActivated.addListener(async ({ tabId, windowId }) => {
  await loaded
  await usedByUser(windowId)
  if (!agentOf(windowId)) return
  const tab = await chrome.tabs.get(tabId)
  tell('page', { window: windowId, tab: tabId, status: tab.status === 'complete' ? 'complete' : 'loading', url: tab.url || '' })
})

// A page an agent's page opened in a new tab stays in the agent's group.
chrome.tabs.onCreated.addListener(async tab => {
  await loaded
  await usedByUser(tab.windowId)
  const agent = agentOf(tab.windowId)
  if (agent && tab.openerTabId != null) {
    agent.from = { ...agent.from, [String(tab.id)]: tab.openerTabId }
    await save()
  }
  if (agent && agent.group != null) {
    try { await chrome.tabs.group({ tabIds: [tab.id], groupId: agent.group }) } catch { }
  }
})

// A tab of the user's own dragged into a window the agents left: that window is the user's.
chrome.tabs.onAttached.addListener((_tabId, { newWindowId }) => usedByUser(newWindowId))

chrome.windows.onRemoved.addListener(async windowId => {
  await loaded
  if (left[String(windowId)]) {
    delete left[String(windowId)]
    await save()
  }
  if (!agentOf(windowId)) return
  delete agents[String(windowId)]
  tell('closed', { window: windowId })
  await save()
})

chrome.runtime.onMessage.addListener((message, sender) => {
  if (!message || typeof message !== 'object') return
  const panel = !!sender.url && sender.url.startsWith(chrome.runtime.getURL(''))
  const agentPage = !!sender.tab && !!agentOf(sender.tab.windowId)
  if (message.urpal === 'used' && sender.tab) usedByUser(sender.tab.windowId)
  if (message.urpal === 'decide' && (panel || agentPage) && (message.decision === 'run' || message.decision === 'cancel')) {
    // From the card on the page (a real click) or the side panel: urPal decides, and closes every copy of the card.
    tell('decide', { id: String(message.id), decision: message.decision })
    for (const [window, agent] of Object.entries(agents)) {
      if (agent.card && agent.card.id === message.id) AGENT_COMMANDS.card_close({ window, id: message.id })
    }
  } else if (panel && !sender.tab) {
    // Only urPal's own side panel asks these.
    if (message.urpal === 'ask') tell('ask', { text: String(message.text || '').slice(0, 2000) })
    else if (message.urpal === 'stop') tell('stop')
    else if (message.urpal === 'show') tell('show', { window: Number(message.window) })
  }
})

chrome.notifications.onButtonClicked.addListener((id, button) => {
  if (id.startsWith('done-') && button === 0) tell('show', { window: Number(id.slice(5)) })
  chrome.notifications.clear(id)
})

// ---------- the right-click menu, the side panel and its shortcut ----------

async function menus() {
  try {
    await chrome.contextMenus.removeAll()
    chrome.contextMenus.create({ id: 'urpal', title: 'urPal for Chrome', contexts: ['page', 'selection', 'link'] })
    chrome.contextMenus.create({ id: 'ask', parentId: 'urpal', title: 'Ask urPal about "%s"', contexts: ['selection'] })
    chrome.contextMenus.create({ id: 'ask-page', parentId: 'urpal', title: 'Ask urPal about this page', contexts: ['page', 'link'] })
    const list = Object.entries(agents)
    for (const [window, agent] of list) {
      chrome.contextMenus.create({ id: 'compare-' + window, parentId: 'urpal', title: `Compare with ${agent.name}'s page`, contexts: ['page', 'selection'] })
    }
    for (const [window, agent] of list) {
      chrome.contextMenus.create({ id: 'hand-' + window, parentId: 'urpal', title: `Hand this tab to ${agent.name}`, contexts: ['page'] })
    }
    if (list.length) chrome.contextMenus.create({ id: 'stop', parentId: 'urpal', title: list.length > 1 ? 'Stop both agents' : 'Stop the agent', contexts: ['page', 'selection'] })
    chrome.contextMenus.create({ id: 'panel', parentId: 'urpal', title: "Open urPal's side panel", contexts: ['page', 'selection', 'link'] })
  } catch { /* menus are rebuilt with the next change */ }
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const id = String(info.menuItemId)
  // Chrome opens the side panel only straight from the user's click, so before anything is awaited.
  if (tab && (id === 'panel' || id === 'ask' || id === 'ask-page' || id.startsWith('compare-'))) {
    chrome.sidePanel.open({ windowId: tab.windowId }).catch(() => {})
  }
  await loaded
  const page = tab ? `"${tab.title || ''}" (${tab.url || ''})` : 'this page'
  if (id === 'panel') return
  if (id === 'stop') return tell('stop')
  if (id === 'ask' && info.selectionText) {
    return tell('ask', { text: `Tell me about this text from the page ${page}: "${info.selectionText.slice(0, 1200)}"` })
  }
  if (id === 'ask-page') {
    return tell('ask', { text: `Tell me what matters on the page ${info.linkUrl ? '(' + info.linkUrl + ')' : page}.` })
  }
  if (id.startsWith('compare-')) {
    const window = id.slice(8)
    const agent = agentOf(window)
    const theirs = agent ? await activeTab(window).catch(() => null) : null
    if (!agent || !theirs) return
    return tell('ask', { text: `Compare the page ${page} with ${agent.name}'s page "${theirs.title || ''}" (${theirs.url || ''}) and tell me the difference that matters.` })
  }
  if (id.startsWith('hand-') && tab) {
    const window = Number(id.slice(5))
    const agent = agentOf(window)
    if (!agent || tab.windowId === window) return
    await chrome.tabs.move(tab.id, { windowId: window, index: -1 })
    agent.handed = [...(agent.handed || []), tab.id]
    await save()
    if (agent.group != null) { try { await chrome.tabs.group({ tabIds: [tab.id], groupId: agent.group }) } catch { } }
    await chrome.tabs.update(tab.id, { active: true })
  }
})

chrome.commands.onCommand.addListener((command, tab) => {
  if (command === 'open-panel' && tab) chrome.sidePanel.open({ windowId: tab.windowId })
})

chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {})
loaded.then(menus)
