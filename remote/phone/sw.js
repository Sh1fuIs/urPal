// urPal phone page: shows notifications the relay delivers while the page is closed. Each one was encrypted on
// the PC with the pairing key, so it's decrypted here, with the key from this browser's storage.
const TO_PHONE = new TextEncoder().encode('urpal/1 to-phone')

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))

function pairing() {
  return new Promise(resolve => {
    const open = indexedDB.open('urpal', 1)
    open.onupgradeneeded = () => open.result.createObjectStore('pair')
    open.onerror = () => resolve(null)
    open.onsuccess = () => {
      const request = open.result.transaction('pair').objectStore('pair').get('main')
      request.onsuccess = () => resolve(request.result || null)
      request.onerror = () => resolve(null)
    }
  })
}

async function readable(text) {
  try {
    const pair = await pairing()
    const raw = Uint8Array.from(atob(text), c => c.charCodeAt(0))
    const key = await crypto.subtle.importKey('raw', pair.key, 'AES-GCM', false, ['decrypt'])
    const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: raw.slice(0, 12), additionalData: TO_PHONE }, key, raw.slice(12))
    const message = JSON.parse(new TextDecoder().decode(plain))
    if (Math.abs(Date.now() - message.at) > 15 * 60 * 1000) return null
    return { title: String(message.title || 'urPal'), body: String(message.body || '') }
  } catch {
    return { title: 'urPal', body: 'Open urPal to see what\'s new.' }
  }
}

self.addEventListener('push', event => {
  event.waitUntil((async () => {
    const note = await readable(event.data ? event.data.text() : '')
    if (!note) return
    await self.registration.showNotification(note.title, { body: note.body, icon: '/icon.png', badge: '/icon.png', tag: 'urpal', renotify: true })
  })())
})

self.addEventListener('notificationclick', event => {
  event.notification.close()
  event.waitUntil((async () => {
    const open = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    for (const client of open) if ('focus' in client) return client.focus()
    return self.clients.openWindow('/')
  })())
})
