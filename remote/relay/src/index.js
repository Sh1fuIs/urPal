// urPal's phone relay (Cloudflare Worker + Durable Object).
//
// A "room" joins one PC and one phone. Its name is a hash of the pair's secret key, so the relay never learns
// the key. Everything the two send each other is AES-GCM encrypted with that key before it gets here; the relay
// only forwards it, and tells each side whether the other is online.
//
// Frames (JSON text):
//   {t:"msg", d}       either side -> the other side (d: encrypted, base64)
//   {t:"sub", sub}     phone: its Web Push subscription, so the relay can wake it when the page is closed
//   {t:"unsub"}        phone: forget its subscriptions
//   {t:"push", d}      PC: notify the phone (d: encrypted text) if no phone page is open
//   {t:"ping"}         either side: keepalive, answered {t:"pong"} without waking the room
//   {t:"peers", pc, phone}   relay -> both: how many of each are connected

import { DurableObject } from 'cloudflare:workers'

const ROOM = /^[0-9a-f]{64}$/
const ROLES = ['pc', 'phone']
const MAX_FRAME = 1_000_000          // Cloudflare's WebSocket limit is 1 MiB
const MAX_SOCKETS = 4                // per role and room
const MAX_SUBS = 5
const PUSH_HOSTS = /^(fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|push\.services\.mozilla\.com|web\.push\.apple\.com|[a-z0-9-]+\.notify\.windows\.com)$/

export default {
  async fetch(request, env) {
    const url = new URL(request.url)
    const ws = url.pathname.match(/^\/ws\/([0-9a-f]{64})$/)
    if (ws) {
      const role = url.searchParams.get('role')
      if (request.headers.get('Upgrade') !== 'websocket' || !ROLES.includes(role)) return new Response('Expected a WebSocket', { status: 426 })
      return env.ROOMS.get(env.ROOMS.idFromName(ws[1])).fetch(request)
    }
    if (url.pathname === '/vapid') {
      return new Response(JSON.stringify({ key: env.VAPID_PUBLIC || '' }), { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } })
    }
    return env.ASSETS.fetch(request)
  },
}

export class Room extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env)
    this.ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair('{"t":"ping"}', '{"t":"pong"}'))
  }

  async fetch(request) {
    const role = new URL(request.url).searchParams.get('role')
    if (!ROLES.includes(role) || !ROOM.test(new URL(request.url).pathname.slice(4))) return new Response('Bad room', { status: 400 })
    if (this.ctx.getWebSockets(role).length >= MAX_SOCKETS) return new Response('Too many connections', { status: 429 })
    const [client, server] = Object.values(new WebSocketPair())
    this.ctx.acceptWebSocket(server, [role])
    this.presence()
    return new Response(null, { status: 101, webSocket: client })
  }

  role(ws) {
    return this.ctx.getTags(ws)[0]
  }

  open(role, except) {
    return this.ctx.getWebSockets(role).filter(s => s !== except && s.readyState === WebSocket.OPEN)
  }

  presence(except) {
    const frame = JSON.stringify({ t: 'peers', pc: this.open('pc', except).length, phone: this.open('phone', except).length })
    for (const s of this.ctx.getWebSockets()) if (s !== except) { try { s.send(frame) } catch {} }
  }

  async webSocketMessage(ws, message) {
    if (typeof message !== 'string' || message.length > MAX_FRAME) return
    let frame
    try { frame = JSON.parse(message) } catch { return }
    if (!frame || typeof frame !== 'object') return
    const role = this.role(ws)
    if (frame.t === 'msg' && typeof frame.d === 'string') {
      const out = JSON.stringify({ t: 'msg', d: frame.d })
      for (const s of this.open(role === 'pc' ? 'phone' : 'pc')) { try { s.send(out) } catch {} }
    } else if (frame.t === 'sub' && role === 'phone') {
      const sub = validSub(frame.sub)
      if (!sub) return
      const subs = ((await this.ctx.storage.get('subs')) || []).filter(s => s.endpoint !== sub.endpoint)
      subs.push(sub)
      await this.ctx.storage.put('subs', subs.slice(-MAX_SUBS))
    } else if (frame.t === 'unsub' && role === 'phone') {
      await this.ctx.storage.delete('subs')
    } else if (frame.t === 'push' && role === 'pc' && typeof frame.d === 'string' && frame.d.length <= 3000) {
      if (this.open('phone').length) return              // the page is open and gets the message itself
      const subs = (await this.ctx.storage.get('subs')) || []
      if (!subs.length || !this.env.VAPID_PUBLIC || !this.env.VAPID_PRIVATE) return
      const keep = []
      for (const sub of subs) {
        let status = 0
        try { status = await webPush(sub, frame.d, this.env) } catch {}
        if (status !== 404 && status !== 410) keep.push(sub)  // gone: the phone turned notifications off
      }
      if (keep.length !== subs.length) await this.ctx.storage.put('subs', keep)
    }
  }

  async webSocketClose(ws) {
    this.presence(ws)
  }

  async webSocketError(ws) {
    this.presence(ws)
  }
}

function validSub(sub) {
  try {
    const endpoint = new URL(sub.endpoint)
    if (endpoint.protocol !== 'https:' || !PUSH_HOSTS.test(endpoint.hostname)) return null
    const { p256dh, auth } = sub.keys
    if (!/^[A-Za-z0-9_-]{80,100}$/.test(p256dh) || !/^[A-Za-z0-9_-]{16,32}$/.test(auth)) return null
    return { endpoint: endpoint.href, keys: { p256dh, auth } }
  } catch {
    return null
  }
}

// ---------- Web Push (RFC 8291 payload encryption, RFC 8292 VAPID) ----------

const enc = new TextEncoder()
const b64u = bytes => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const unb64u = text => Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((text.length + 3) % 4)), c => c.charCodeAt(0))
const concat = (...parts) => {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0))
  let at = 0
  for (const p of parts) { out.set(p, at); at += p.length }
  return out
}

async function hkdf(salt, ikm, info, length) {
  const key = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits'])
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt, info }, key, length * 8))
}

async function vapidHeader(endpoint, env) {
  const pub = unb64u(env.VAPID_PUBLIC)
  const key = await crypto.subtle.importKey('jwk', {
    kty: 'EC', crv: 'P-256', d: env.VAPID_PRIVATE, x: b64u(pub.slice(1, 33)), y: b64u(pub.slice(33, 65)),
  }, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign'])
  const header = b64u(enc.encode(JSON.stringify({ typ: 'JWT', alg: 'ES256' })))
  const claims = b64u(enc.encode(JSON.stringify({
    aud: new URL(endpoint).origin, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: 'https://github.com/Sh1fuIs/urPal',
  })))
  const signature = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, enc.encode(`${header}.${claims}`))
  return `vapid t=${header}.${claims}.${b64u(signature)}, k=${env.VAPID_PUBLIC}`
}

async function webPush(sub, text, env) {
  const uaPublic = unb64u(sub.keys.p256dh)
  const authSecret = unb64u(sub.keys.auth)
  const local = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits'])
  const asPublic = new Uint8Array(await crypto.subtle.exportKey('raw', local.publicKey))
  const peer = await crypto.subtle.importKey('raw', uaPublic, { name: 'ECDH', namedCurve: 'P-256' }, false, [])
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: peer }, local.privateKey, 256))
  const ikm = await hkdf(authSecret, shared, concat(enc.encode('WebPush: info\0'), uaPublic, asPublic), 32)
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const cek = await hkdf(salt, ikm, enc.encode('Content-Encoding: aes128gcm\0'), 16)
  const nonce = await hkdf(salt, ikm, enc.encode('Content-Encoding: nonce\0'), 12)
  const aes = await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['encrypt'])
  const sealed = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce }, aes, concat(enc.encode(text), new Uint8Array([2]))))
  const recordSize = new Uint8Array([0, 0, 16, 0])  // 4096
  const body = concat(salt, recordSize, new Uint8Array([asPublic.length]), asPublic, sealed)
  const response = await fetch(sub.endpoint, {
    method: 'POST',
    headers: {
      Authorization: await vapidHeader(sub.endpoint, env), TTL: '600', Urgency: 'high',
      'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream',
    },
    body,
  })
  return response.status
}
