// urPal's phone page. Pairs with a PC through the key in the QR code's link (the part after #, which browsers
// never send to a server), then talks to it through the relay. Every message is AES-256-GCM encrypted with that
// key, so the relay only ever passes along data it can't read. The key stays in this browser's storage.

const TO_PC = new TextEncoder().encode('urpal/1 to-pc')
const TO_PHONE = new TextEncoder().encode('urpal/1 to-phone')
const $ = id => document.getElementById(id)

const state = {
  pair: null,          // {key: Uint8Array, room, pc, id}
  pending: false,      // waiting for the PC to welcome a new pairing
  aes: null,
  socket: null,
  pcOnline: false,
  tasks: new Map(),    // id -> {task, events, el}
  waiting: new Set(),  // approval ids still waiting for an answer
  canStop: false,      // the PC's urPal has the Stop button (0.9.4 and later)
  delay: 1000,
  pingTimer: 0,
}

// ---------- storage (shared with sw.js, which decrypts notifications) ----------

function db() {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open('urpal', 1)
    open.onupgradeneeded = () => open.result.createObjectStore('pair')
    open.onsuccess = () => resolve(open.result)
    open.onerror = () => reject(open.error)
  })
}
async function stored(value) {
  const base = await db()
  return new Promise((resolve, reject) => {
    const tx = base.transaction('pair', value === undefined ? 'readonly' : 'readwrite')
    const store = tx.objectStore('pair')
    const request = value === undefined ? store.get('main') : value === null ? store.delete('main') : store.put(value, 'main')
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

// ---------- encryption ----------

const b64 = bytes => btoa(String.fromCharCode(...bytes))
const unb64 = text => Uint8Array.from(atob(text), c => c.charCodeAt(0))
const unb64url = text => unb64(text.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((text.length + 3) % 4))
function bytesToB64(bytes) {
  let out = ''
  for (let i = 0; i < bytes.length; i += 0x8000) out += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(out)
}

async function roomFor(key) {
  const prefix = new TextEncoder().encode('urpal-room:')
  const joined = new Uint8Array(prefix.length + key.length)
  joined.set(prefix)
  joined.set(key, prefix.length)
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', joined))
  return [...hash].map(b => b.toString(16).padStart(2, '0')).join('')
}

async function seal(message) {
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const nonce = [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, '0')).join('')
  const body = new TextEncoder().encode(JSON.stringify({ ...message, at: Date.now(), n: nonce }))
  const sealed = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: TO_PC }, state.aes, body))
  const out = new Uint8Array(12 + sealed.length)
  out.set(iv)
  out.set(sealed, 12)
  return bytesToB64(out)
}

async function unseal(text) {
  const raw = unb64(text)
  const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: raw.slice(0, 12), additionalData: TO_PHONE }, state.aes, raw.slice(12))
  return JSON.parse(new TextDecoder().decode(plain))
}

// ---------- connection ----------

function setStatus(kind, text) {
  const pill = $('status')
  pill.dataset.state = kind
  pill.querySelector('span').textContent = text
  $('send').disabled = kind !== 'online' || !$('prompt').value.trim()
}

function connect() {
  if (!state.pair || (state.socket && state.socket.readyState <= 1)) return
  setStatus('connecting', 'Connecting…')
  const socket = new WebSocket(`${location.origin.replace(/^http/, 'ws')}/ws/${state.pair.room}?role=phone`)
  state.socket = socket
  socket.onopen = () => {
    state.delay = 1000
    clearInterval(state.pingTimer)
    state.pingTimer = setInterval(() => socket.readyState === 1 && socket.send('{"t":"ping"}'), 25000)
  }
  socket.onmessage = event => onFrame(event.data)
  socket.onclose = () => {
    clearInterval(state.pingTimer)
    if (state.socket !== socket) return
    state.socket = null
    state.pcOnline = false
    if (!state.pair) return
    setStatus('offline', 'Reconnecting…')
    setTimeout(connect, state.delay)
    state.delay = Math.min(state.delay * 2, 30000)
  }
}

async function send(message) {
  if (!state.socket || state.socket.readyState !== 1) return false
  state.socket.send(JSON.stringify({ t: 'msg', d: await seal(message) }))
  return true
}

async function onFrame(text) {
  let frame
  try { frame = JSON.parse(text) } catch { return }
  if (frame.t === 'peers') {
    const was = state.pcOnline
    state.pcOnline = frame.pc > 0
    if (state.pending) {
      setStatus(state.pcOnline ? 'connecting' : 'offline', state.pcOnline ? 'Pairing…' : 'Waiting for your PC…')
      $('unpaired').hidden = state.pcOnline
      $('unpaired').querySelector('h1').textContent = 'Waiting for your PC'
    }
    else setStatus(state.pcOnline ? 'online' : 'offline', state.pcOnline ? (state.pair.pc || 'PC') + ' online' : 'PC offline')
    if (state.pcOnline && !was) send({ type: state.pending ? 'hello' : 'sync', device: deviceName() })
    return
  }
  if (frame.t !== 'msg') return
  let message
  try { message = await unseal(frame.d) } catch { return }
  onMessage(message)
}

function deviceName() {
  const ua = navigator.userAgent
  const device = /iPhone/.test(ua) ? 'iPhone' : /iPad|Macintosh.*Mobile/.test(ua) ? 'iPad' : /Android/.test(ua) ? (ua.match(/Android[^;]*;\s*([^;)]+?)(?:\sBuild|\))/)?.[1] || 'Android phone') : 'Browser'
  const browser = /CriOS|Chrome/.test(ua) ? 'Chrome' : /FxiOS|Firefox/.test(ua) ? 'Firefox' : /EdgiOS|Edg/.test(ua) ? 'Edge' : /Safari/.test(ua) ? 'Safari' : ''
  return browser ? `${device} · ${browser}` : device
}

// ---------- messages from the PC ----------

async function onMessage(message) {
  switch (message.type) {
    case 'welcome':
      state.pending = false
      state.pair = { ...state.pair, pc: message.pc, id: message.id, pending: false }
      await stored(state.pair)
      showPaired()
      toast(`Paired with ${message.pc}`)
      break
    case 'state':
      state.pair.pc = message.pc
      state.waiting = new Set(message.waiting || [])
      state.canStop = message.can_stop === true
      $('feed').replaceChildren()
      state.tasks.clear()
      for (const task of message.tasks) {
        addTask(task)
        for (const event of task.events) addEvent(task.id, event)
      }
      // a card that was answered or ended while this phone was away (its result may not be in the history)
      for (const card of document.querySelectorAll('.approval:not(.settled)')) {
        if (!state.waiting.has(card.dataset.approval)) settle(card, 'ended')
      }
      setStatus('online', `${message.pc} online`)
      scrollDown()
      break
    case 'task':
      addTask(message.task)
      scrollDown()
      break
    case 'event':
      if (message.event.type === 'approval') state.waiting.add(message.event.id)
      if (message.event.type === 'approval_result') state.waiting.delete(message.event.id)
      addEvent(message.task, message.event)
      scrollDown()
      break
    case 'shot': {
      const card = document.querySelector(`[data-approval="${CSS.escape(message.id)}"]`)
      if (card) showShot(card, message.png)
      break
    }
    case 'busy':
      toast(message.message)
      break
    case 'stopping':
      if (!message.stopped) {
        toast('Nothing is running on your PC.')
        for (const { stop } of state.tasks.values()) { stop.disabled = false; stop.textContent = 'Stop' }
      }
      break
    case 'decided':
      if (!message.ok) toast('That approval already ended.')
      break
    case 'unpaired':
      await forget('This phone was unpaired from your PC.')
      break
  }
}

// ---------- the feed ----------

function el(tag, className, text) {
  const node = document.createElement(tag)
  if (className) node.className = className
  if (text !== undefined) node.textContent = text
  return node
}

function addTask(task) {
  if (state.tasks.has(task.id)) return
  const box = el('article', 'task')
  const prompt = el('p', 'prompt', task.prompt)
  const from = el('span', 'from', task.from === 'phone' ? 'From this phone' : 'Started on your PC')
  const status = el('p', 'status running')
  const stop = el('button', 'stop', 'Stop')
  stop.type = 'button'
  stop.onclick = async () => {
    stop.disabled = true
    stop.textContent = 'Stopping…'
    if (!(await send({ type: 'stop' }))) {
      stop.disabled = false
      stop.textContent = 'Stop'
      toast('Not connected to your PC.')
    }
  }
  box.append(from, prompt, status)
  if (state.canStop) box.append(stop)
  $('feed').append(box)
  state.tasks.set(task.id, { task, box, status, stop })
}

function addEvent(taskId, event) {
  const entry = state.tasks.get(taskId)
  if (!entry) return
  const { box, status, stop } = entry
  switch (event.type) {
    case 'status':
      status.textContent = event.label || ''
      break
    case 'reply':
      if (event.text) box.insertBefore(el('p', 'reply', event.text), status)
      break
    case 'approval':
      box.insertBefore(approvalCard(event), status)
      break
    case 'approval_result': {
      const card = box.querySelector(`[data-approval="${CSS.escape(event.id)}"]`)
      if (card) settle(card, event.decision)
      break
    }
    case 'done':
    case 'error':
      status.classList.remove('running')
      status.classList.toggle('failed', event.type === 'error')
      status.textContent = event.type === 'error' ? event.message || 'Something went wrong' : `${event.completed ? '✓ ' : ''}${event.label || 'Done'}`
      for (const card of box.querySelectorAll('.approval:not(.settled)')) settle(card, 'ended')
      stop.remove()
      break
  }
}

function approvalCard(event) {
  const card = el('div', 'approval')
  card.dataset.approval = event.id
  card.append(el('p', 'approval-kicker', 'Needs your OK'), el('h3', '', event.title || 'Approve this step?'))
  if (event.detail) card.append(el('pre', 'detail', typeof event.detail === 'string' ? event.detail : JSON.stringify(event.detail, null, 1)))
  if (event.explanation) card.append(el('p', 'explain', event.explanation))
  if (event.shot) showShot(card, event.shot)
  const row = el('div', 'buttons')
  const deny = el('button', 'deny', 'Deny')
  const approve = el('button', 'approve', event.confirm || 'Approve')
  deny.type = approve.type = 'button'
  deny.onclick = () => answer(card, 'cancel')
  approve.onclick = () => answer(card, 'run')
  row.append(deny, approve)
  card.append(row)
  if (event.trust_folder) {
    const name = event.trust_folder.split(/[\\/]/).filter(Boolean).pop() || event.trust_folder
    const trust = el('button', 'trust', `${event.confirm || 'Approve'} and trust ${name}`)
    trust.type = 'button'
    trust.title = event.trust_folder
    trust.onclick = () => answer(card, 'trust')
    const note = el('p', 'trust-note', 'Commands that only work in this folder then run without asking. Deleting, downloading and installing still ask.')
    row.after(trust, note)
  }
  return card
}

function showShot(card, png) {
  if (card.querySelector('img.shot')) return
  const img = el('img', 'shot')
  img.alt = 'Your PC screen at this step'
  img.src = `data:image/png;base64,${png}`
  img.onclick = () => img.classList.toggle('zoom')
  card.insertBefore(img, card.querySelector('.buttons'))
}

async function answer(card, decision) {
  for (const button of card.querySelectorAll('button')) button.disabled = true
  if (!(await send({ type: 'decide', id: card.dataset.approval, decision }))) {
    for (const button of card.querySelectorAll('button')) button.disabled = false
    toast('Not connected to your PC.')
  }
}

function settle(card, decision) {
  if (card.classList.contains('settled')) return
  card.classList.add('settled')
  card.querySelector('.buttons')?.remove()
  card.querySelector('.trust')?.remove()
  card.querySelector('.trust-note')?.remove()
  const text = { run: 'Approved', cancel: 'Denied', timeout: 'Timed out' }[decision] || 'Ended'
  card.append(el('p', `result ${decision}`, text))
  card.querySelector('img.shot')?.remove()
}

function scrollDown() {
  requestAnimationFrame(() => window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' }))
}

let toastTimer = 0
function toast(text) {
  const box = $('toast')
  box.textContent = text
  box.hidden = false
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { box.hidden = true }, 3500)
}

// ---------- composer, menu, notifications ----------

function showPaired() {
  $('unpaired').hidden = true
  $('composer').hidden = false
  $('menu-button').hidden = false
  $('paired-with').textContent = state.pair.pc ? `Paired with ${state.pair.pc}.` : ''
}

async function forget(message) {
  state.pair = null
  state.pending = false
  await stored(null)
  try { await (await navigator.serviceWorker?.getRegistration())?.pushManager.getSubscription().then(s => s?.unsubscribe()) } catch {}
  state.socket?.close()
  state.socket = null
  $('feed').replaceChildren()
  state.tasks.clear()
  $('composer').hidden = true
  $('menu-button').hidden = true
  $('unpaired').querySelector('h1').textContent = 'Use urPal from your phone'
  $('unpaired').hidden = false
  setStatus('offline', 'Not paired')
  if (message) toast(message)
}

function wireUi() {
  const prompt = $('prompt')
  prompt.addEventListener('input', () => {
    prompt.style.height = 'auto'
    prompt.style.height = `${Math.min(prompt.scrollHeight, 140)}px`
    $('send').disabled = !state.pcOnline || state.pending || !prompt.value.trim()
  })
  $('composer').addEventListener('submit', async event => {
    event.preventDefault()
    const text = prompt.value.trim()
    if (!text) return
    if (await send({ type: 'task', prompt: text })) {
      prompt.value = ''
      prompt.dispatchEvent(new Event('input'))
    } else toast('Not connected to your PC.')
  })
  prompt.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !('ontouchstart' in window)) {
      event.preventDefault()
      $('composer').requestSubmit()
    }
  })
  $('menu-button').onclick = () => { updateNotifyButton(); $('menu').showModal() }
  $('menu-close').onclick = () => $('menu').close()
  $('unpair-button').onclick = async () => {
    if (!confirm('Unpair this phone? You can pair it again any time from urPal\'s Settings.')) return
    await send({ type: 'bye' })
    $('menu').close()
    await forget('Unpaired.')
  }
  $('notify-button').onclick = enableNotifications
  document.addEventListener('visibilitychange', () => { if (!document.hidden) connect() })
}

function updateNotifyButton() {
  const button = $('notify-button')
  const note = $('notify-note')
  const standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone
  if (!('Notification' in window) || !('PushManager' in window)) {
    button.disabled = true
    note.textContent = /iPhone|iPad/.test(navigator.userAgent) && !standalone
      ? 'On iPhone, tap Share → Add to Home Screen, open urPal from there, then turn on notifications.'
      : 'This browser can\'t show notifications.'
    return
  }
  button.disabled = Notification.permission === 'denied'
  button.textContent = Notification.permission === 'granted' ? 'Notifications are on' : 'Turn on notifications'
  note.textContent = Notification.permission === 'denied'
    ? 'Notifications are blocked for this page in your browser settings.'
    : 'Get a notification when urPal needs your OK or finishes a task, even with this page closed.'
}

async function enableNotifications() {
  try {
    if ((await Notification.requestPermission()) !== 'granted') return updateNotifyButton()
    const registration = await navigator.serviceWorker.ready
    const { key } = await (await fetch('/vapid')).json()
    if (!key) { toast('Notifications aren\'t set up on this relay yet.'); return }
    const subscription = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: unb64url(key) })
    const json = subscription.toJSON()
    state.socket?.send(JSON.stringify({ t: 'sub', sub: { endpoint: json.endpoint, keys: json.keys } }))
    toast('Notifications are on.')
  } catch {
    toast('Couldn\'t turn on notifications.')
  }
  updateNotifyButton()
}

// ---------- start ----------

async function start() {
  wireUi()
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {})
  const fragment = location.hash.slice(1)
  if (fragment) {
    history.replaceState(null, '', location.pathname)   // the key never stays in the address bar or history
    try {
      const key = unb64url(fragment)
      if (key.length === 32) {
        state.pair = { key, room: await roomFor(key), pc: '', id: '', pending: true }
        state.pending = true
      }
    } catch {}
  }
  if (!state.pair) {
    try { state.pair = (await stored()) || null } catch { state.pair = null }
    state.pending = !!state.pair?.pending
  }
  if (!state.pair) {
    $('unpaired').hidden = false
    setStatus('offline', 'Not paired')
    return
  }
  state.aes = await crypto.subtle.importKey('raw', state.pair.key, 'AES-GCM', false, ['encrypt', 'decrypt'])
  if (state.pending) {
    await stored(state.pair)    // kept now, so a reload while pairing doesn't lose it; welcomed below
    $('unpaired').hidden = true
    setStatus('connecting', 'Pairing…')
  } else showPaired()
  connect()
}

start()
