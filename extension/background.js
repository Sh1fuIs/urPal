// urPal for Chrome: lets urPal (running on this PC) open, read and use web pages in its own "urPal" tab group,
// in the background and signed in as you, without touching your own tabs. When urPal splits a task between two agents,
// each one gets a window of its own in a tab group of its colour (agents.js). It only talks to urPal on this computer
// (127.0.0.1) and never sends anything anywhere else. It clicks and types only in urPal's own tabs.
const BRIDGE = 'http://127.0.0.1:47613/bridge/'
const HEADERS = { 'X-urPal-Bridge': '1' }
const GROUP = 'urPal'
const REF = /^e\d{1,4}$/
let polling = false

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))

/** Ask urPal for the next job and start it, then ask for the next one at once: jobs run side by side, so one agent's
 * page that is slow to answer never holds up the other agent. Stops when urPal isn't running; the alarm restarts it. */
async function poll() {
  if (polling) return
  polling = true
  try {
    for (;;) {
      await chrome.runtime.getPlatformInfo() // an extension call keeps this worker awake while urPal is running
      let response
      try {
        response = await fetch(BRIDGE + 'poll', {
          headers: { ...HEADERS, 'X-urPal-Version': chrome.runtime.getManifest().version }, cache: 'no-store',
        })
      } catch {
        return // urPal isn't running
      }
      if (response.status === 204) continue
      if (!response.ok) return
      start(await response.json())
    }
  } finally {
    polling = false
  }
}

function start(job) {
  // After this urPal does it another way (the mouse, a paste): done here too, a text was typed twice.
  const by = Number.isFinite(job.until) ? job.until * 1000 - 150 : 0
  run(job.cmd, { ...job.args, by })
    .catch(error => ({ ok: false, error: String((error && error.message) || error) }))
    .then(result => fetch(BRIDGE + 'result', {
      method: 'POST', headers: { ...HEADERS, 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: job.id, result }),
    }))
    .catch(() => {})
}

/** Tells urPal something it didn't ask for (a page loaded, a card answered). Never waits for an answer. */
function tell(kind, fields = {}) {
  fetch(BRIDGE + 'event', {
    method: 'POST', headers: { ...HEADERS, 'Content-Type': 'application/json' }, body: JSON.stringify({ kind, ...fields }),
  }).catch(() => {})
}

async function run(cmd, args) {
  if (args.by && Date.now() > args.by) return TOO_LATE
  if (AGENT_COMMANDS[cmd]) return AGENT_COMMANDS[cmd](args)
  switch (cmd) {
    case 'hello': return { ok: true, version: chrome.runtime.getManifest().version }
    case 'reload': // urPal has a newer version of this extension in its folder: load it
      setTimeout(() => chrome.runtime.reload(), 300)
      return { ok: true }
    case 'open': return open(String(args.url || ''))
    case 'read': return read(await tabFor(args.tab, true))
    case 'click': return click(await tabFor(args.tab), String(args.ref || ''))
    case 'type': return type(await tabFor(args.tab), String(args.ref || ''), String(args.text || ''), !!args.enter)
    case 'tabs': return tabs(!!args.all)
    case 'show': { // hand the page to the user: out of urPal's group, in front, Chrome brought up
      const tab = await tabFor(args.tab)
      await chrome.tabs.ungroup(tab.id)
      await chrome.tabs.update(tab.id, { active: true })
      await chrome.windows.update(tab.windowId, { focused: true })
      return { ok: true, tab: tab.id }
    }
    case 'close': {
      const tab = await tabFor(args.tab)
      await chrome.tabs.remove(tab.id)
      return { ok: true }
    }
  }
  return { ok: false, error: 'Unknown command: ' + cmd }
}

async function group() {
  const [found] = await chrome.tabGroups.query({ title: GROUP })
  return found
}

/** A tab urPal may use: its own tabs for clicking and typing; any tab for reading. */
async function tabFor(id, anyTab = false) {
  let tab
  try {
    tab = await chrome.tabs.get(Number(id))
  } catch {
    throw new Error('That tab is closed. Open the page again.')
  }
  const own = await group()
  if (!anyTab && !(own && tab.groupId === own.id)) {
    throw new Error("That tab isn't one of urPal's. urPal only clicks and types in its own tabs: open the page with chrome_open.")
  }
  return tab
}

async function open(url) {
  if (!/^https?:\/\//i.test(url)) return { ok: false, error: 'Only http and https pages can be opened.' }
  const own = await group()
  let windowId = own ? own.windowId : undefined
  if (windowId === undefined) {
    try {
      windowId = (await chrome.windows.getLastFocused({ windowTypes: ['normal'] })).id
    } catch {
      windowId = (await chrome.windows.create({ focused: false, state: 'minimized' })).id
    }
  }
  const tab = await chrome.tabs.create({ url, active: false, windowId })
  if (own) {
    await chrome.tabs.group({ tabIds: [tab.id], groupId: own.id })
  } else {
    const groupId = await chrome.tabs.group({ tabIds: [tab.id], createProperties: { windowId } })
    await chrome.tabGroups.update(groupId, { title: GROUP, color: 'purple', collapsed: true })
  }
  await settle(tab.id)
  await point(tab, '', 'read')
  return read(await chrome.tabs.get(tab.id))
}

/** Wait until the page is ready to read: loaded (at most 10 s), then until it stops changing (at most 3 s). Apps
 * like X never quite finish loading, so this waits for the page to go quiet instead of for a timeout. */
async function settle(id) {
  for (let i = 0; i < 40; i++) {
    const tab = await chrome.tabs.get(id)
    if (tab.status === 'complete') break
    await sleep(250)
  }
  try {
    await chrome.scripting.executeScript({ target: { tabId: id }, func: quiet, args: [500, 3000] })
  } catch { /* a page urPal can't script (chrome://, the Web Store): nothing to wait for */ }
}

/** Runs in the page: resolves once nothing on it has changed for `idle` ms, or after `most` ms. */
function quiet(idle, most) {
  return new Promise(resolve => {
    let timer = setTimeout(done, idle)
    const cap = setTimeout(done, most)
    const watcher = new MutationObserver(() => {
      clearTimeout(timer)
      timer = setTimeout(done, idle)
    })
    watcher.observe(document.documentElement, { childList: true, subtree: true, characterData: true })
    function done() {
      watcher.disconnect()
      clearTimeout(timer)
      clearTimeout(cap)
      resolve(true)
    }
  })
}

async function inPage(tab, func, args = []) {
  const [first] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func, args })
  return first && first.result
}

async function read(tab) {
  const page = await inPage(tab, snapshot, [40000])
  return { ok: true, tab: tab.id, ...page }
}

/** Runs in the page: its text, and the things on it that can be clicked or typed into, each with a ref. */
function snapshot(limit) {
  const pick = 'a[href],button,input,textarea,select,summary,[role=button],[role=link],[role=tab],[role=menuitem],' +
    '[role=checkbox],[role=switch],[role=option],[role=textbox],[contenteditable=""],[contenteditable=true]'
  document.querySelectorAll('[data-urpal-ref]').forEach(el => el.removeAttribute('data-urpal-ref'))
  const elements = []
  let n = 0
  for (const el of document.querySelectorAll(pick)) {
    const box = el.getBoundingClientRect()
    const style = getComputedStyle(el)
    if (style.display === 'none' || style.visibility === 'hidden' || (box.width === 0 && box.height === 0)) continue
    const field = /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable
    const label = (el.getAttribute('aria-label') || el.innerText || el.getAttribute('placeholder') || el.title ||
      el.getAttribute('alt') || (el.tagName === 'INPUT' && el.type !== 'password' ? el.value : '') || '')
      .trim().replace(/\s+/g, ' ').slice(0, 80)
    if (!label && !field) continue
    const ref = 'e' + (++n)
    el.setAttribute('data-urpal-ref', ref)
    const item = { ref, kind: el.getAttribute('role') || el.tagName.toLowerCase() + (el.type ? ':' + el.type : ''), label }
    if (el.tagName === 'A') item.href = el.href.slice(0, 200)
    if (el.isContentEditable) item.kind = 'textbox'
    elements.push(item)
    if (n >= 400) break
  }
  const text = (document.body ? document.body.innerText : '').replace(/\n{3,}/g, '\n\n')
  return { title: document.title, url: location.href, text: text.slice(0, limit), truncated: text.length > limit, elements }
}

/** Shows urPal's purple cursor in its own tab, moving to the element with a short note beside it. Never blocks the
 * job: a page that can't be scripted just gets no cursor. */
async function point(tab, ref, verb, enter = false) {
  try {
    await inPage(tab, cursor, [ref, verb, enter])
  } catch { /* chrome:// pages and the Web Store can't show it */ }
}

/** Runs in the page: the purple cursor and its note, in a shadow root so the page's styles can't touch it and
 * pointer-events: none so it never gets in the way. Resolves once the cursor has arrived (and, for a click, pressed).
 * It fades out by itself a few seconds after the last step. */
function cursor(ref, verb, enter) {
  const ID = 'urpal-cursor'
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches
  let host = document.getElementById(ID)
  if (!host) {
    host = document.createElement('div')
    host.id = ID
    host.style.cssText = 'all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483647;transition:opacity .4s'
    const root = host.attachShadow({ mode: 'open' })
    // Built from elements, never from an HTML string: YouTube, Gmail and other sites with Trusted Types refuse those.
    const style = document.createElement('style')
    style.textContent = `
      .glow{position:fixed;inset:0;box-shadow:inset 0 0 0 2px rgba(139,92,246,.6),inset 0 0 32px rgba(139,92,246,.3)}
      .c{position:fixed;left:0;top:0;transition:transform ${still ? 0 : 0.55}s cubic-bezier(.22,.8,.3,1);will-change:transform}
      .c svg{display:block;filter:drop-shadow(0 2px 6px rgba(76,29,149,.6))}
      .tag{position:absolute;left:20px;top:22px;white-space:nowrap;max-width:280px;overflow:hidden;text-overflow:ellipsis;
        font:600 12px/1.25 "Segoe UI",system-ui,sans-serif;color:#fff;background:linear-gradient(135deg,#8b5cf6,#6d28d9);
        padding:5px 10px;border-radius:999px;box-shadow:0 4px 16px rgba(76,29,149,.45);letter-spacing:.1px}
      .tag b{font-weight:800;color:#ede9fe}
      .ring{position:fixed;left:0;top:0;width:36px;height:36px;margin:-18px 0 0 -18px;border-radius:50%;
        border:2px solid #a78bfa;background:rgba(167,139,250,.18);opacity:0}
      .ring.go{animation:press .6s ease-out}
      @keyframes press{from{transform:var(--at) scale(.3);opacity:1}to{transform:var(--at) scale(1.5);opacity:0}}
    `
    const part = cls => { const d = document.createElement('div'); d.className = cls; return d }
    const c0 = part('c')
    const NS = 'http://www.w3.org/2000/svg'
    const svg = document.createElementNS(NS, 'svg')
    for (const [k, v] of [['width', '24'], ['height', '26'], ['viewBox', '0 0 24 26'], ['aria-hidden', 'true']]) svg.setAttribute(k, v)
    const path = document.createElementNS(NS, 'path')
    for (const [k, v] of [['d', 'M3.5 2.5v17.2l4.7-4.3 3.1 7 3.2-1.4-3-6.9 6.5-.3z'], ['fill', '#8b5cf6'], ['stroke', '#fff'],
      ['stroke-width', '1.7'], ['stroke-linejoin', 'round']]) path.setAttribute(k, v)
    svg.appendChild(path)
    c0.append(svg, part('tag'))
    root.append(style, part('glow'), part('ring'), c0)
    document.documentElement.appendChild(host)
    host.at = { x: innerWidth / 2, y: innerHeight / 3 }
    const c = root.querySelector('.c')
    c.style.transition = 'none'
    c.style.transform = `translate(${host.at.x}px,${host.at.y}px)`
    void c.offsetWidth
    c.style.transition = ''
  }
  const root = host.shadowRoot
  const c = root.querySelector('.c'), tag = root.querySelector('.tag'), ring = root.querySelector('.ring')
  const el = ref ? document.querySelector(`[data-urpal-ref="${ref}"]`) : null
  const name = el ? (el.getAttribute('aria-label') || el.innerText || el.getAttribute('placeholder') ||
    (el.labels && el.labels[0] ? el.labels[0].innerText : '') || el.title || '')
    .trim().replace(/\s+/g, ' ').slice(0, 40) : ''
  const note = verb === 'click' ? 'Clicking' : verb === 'type' ? (enter ? 'Typing and sending' : 'Typing') + (name ? ' in' : '') : 'Reading the page'
  tag.textContent = note + ' '
  if (name && verb !== 'read') {
    const b = document.createElement('b')
    b.textContent = name
    tag.appendChild(b)
  }
  host.style.opacity = '1'
  clearTimeout(host.hide)
  host.hide = setTimeout(() => { host.style.opacity = '0' }, 3500)
  if (el) {
    el.scrollIntoView({ block: 'center' })
    const box = el.getBoundingClientRect()
    host.at = verb === 'type' ? { x: box.x + Math.min(28, box.width / 2), y: box.y + box.height / 2 }
      : { x: box.x + box.width / 2, y: box.y + box.height / 2 }
  }
  c.style.transform = `translate(${host.at.x}px,${host.at.y}px)`
  return new Promise(resolve => setTimeout(() => {
    if (verb === 'click') {
      ring.style.setProperty('--at', `translate(${host.at.x}px,${host.at.y}px)`)
      ring.classList.remove('go')
      void ring.offsetWidth
      ring.classList.add('go')
    }
    resolve(true)
  }, still ? 50 : 600))
}

async function click(tab, ref) {
  if (!REF.test(ref)) return { ok: false, error: 'Use a ref like e12 from the page snapshot.' }
  await point(tab, ref, 'click')
  const [before] = await chrome.tabs.query({ active: true, windowId: tab.windowId })
  const done = await inPage(tab, ref => {
    const el = document.querySelector(`[data-urpal-ref="${ref}"]`)
    if (!el) return { ok: false, error: 'That element is gone. Read the page again for fresh refs.' }
    el.scrollIntoView({ block: 'center' })
    const box = el.getBoundingClientRect()
    const at = { bubbles: true, cancelable: true, view: window, clientX: box.x + box.width / 2, clientY: box.y + box.height / 2 }
    el.dispatchEvent(new PointerEvent('pointerdown', at))
    el.dispatchEvent(new MouseEvent('mousedown', at))
    el.dispatchEvent(new PointerEvent('pointerup', at))
    el.dispatchEvent(new MouseEvent('mouseup', at))
    el.click()
    return { ok: true }
  }, [ref])
  if (!done || !done.ok) return done || { ok: false, error: 'The click failed.' }
  await sleep(300) // long enough for a link to start loading the next page
  await settle(tab.id)
  // A link that opened a new tab: keep it in urPal's group and give the user their own tab back.
  const [after] = await chrome.tabs.query({ active: true, windowId: tab.windowId })
  const own = await group()
  if (before && after && after.id !== before.id && own && after.groupId === own.id) {
    await chrome.tabs.update(before.id, { active: true })
    await settle(after.id)
    return read(await chrome.tabs.get(after.id))
  }
  return read(await chrome.tabs.get(tab.id))
}

async function type(tab, ref, text, enter) {
  if (!REF.test(ref)) return { ok: false, error: 'Use a ref like e12 from the page snapshot.' }
  await point(tab, ref, 'type', enter)
  const done = await inPage(tab, (ref, text, enter) => {
    const el = document.querySelector(`[data-urpal-ref="${ref}"]`)
    if (!el) return { ok: false, error: 'That field is gone. Read the page again for fresh refs.' }
    if (el.type === 'password') return { ok: false, error: 'urPal never types into password fields.' }
    el.focus()
    if (el.isContentEditable) {
      const selection = window.getSelection()
      selection.selectAllChildren(el)
      if (!document.execCommand('insertText', false, text)) {
        el.textContent = text
        el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }))
      }
    } else if ('value' in el) {
      const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype
        : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, text) // so React and similar apps notice
      el.dispatchEvent(new Event('input', { bubbles: true }))
      el.dispatchEvent(new Event('change', { bubbles: true }))
    } else {
      return { ok: false, error: "That element can't be typed into." }
    }
    if (enter) {
      const key = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true }
      const handled = !el.dispatchEvent(new KeyboardEvent('keydown', key))
      el.dispatchEvent(new KeyboardEvent('keyup', key))
      if (!handled && el.form) el.form.requestSubmit()
    }
    return { ok: true, typed: (el.isContentEditable ? el.innerText : el.value).slice(0, 300) }
  }, [ref, text, enter])
  if (!done || !done.ok || !enter) return done || { ok: false, error: 'Typing failed.' }
  await sleep(300) // long enough for a link to start loading the next page
  await settle(tab.id)
  return read(await chrome.tabs.get(tab.id))
}

async function tabs(all) {
  const own = await group()
  const list = await chrome.tabs.query({})
  return {
    ok: true,
    tabs: list.filter(tab => all || (own && tab.groupId === own.id)).map(tab => ({
      tab: tab.id, title: tab.title, url: tab.url, active: tab.active, urpal: !!own && tab.groupId === own.id,
    })),
  }
}

// Pages that urPal's tabs open in new tabs stay in urPal's group.
chrome.tabs.onCreated.addListener(async tab => {
  if (tab.openerTabId == null) return
  try {
    const own = await group()
    const opener = await chrome.tabs.get(tab.openerTabId)
    if (own && opener.groupId === own.id) await chrome.tabs.group({ tabIds: [tab.id], groupId: own.id })
  } catch { /* the tab closed */ }
})

importScripts('agents.js') // the agents' windows, groups, page marks, cards and side panel

chrome.alarms.create('urpal', { periodInMinutes: 0.5 })
chrome.alarms.onAlarm.addListener(poll)
chrome.runtime.onStartup.addListener(poll)
chrome.runtime.onInstalled.addListener(poll)
poll()
