const CACHE = 'wildguard-shell-v1'
const API_CACHE = 'wildguard-read-cache-v1'
const SHELL = ['/', '/manifest.webmanifest', '/wildguard.svg']
const READ_API = new Set([
  '/api/meta', '/api/farms', '/api/stats', '/api/alerts', '/api/circles',
  '/api/devices', '/api/risk', '/api/sightings', '/api/outbox', '/api/reports',
])

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
  )
  self.clients.claim()
})

self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/files')) return

  if (READ_API.has(url.pathname)) {
    event.respondWith(
      fetch(request).then((response) => {
        if (response.ok) {
          const copy = response.clone()
          caches.open(API_CACHE).then((cache) => cache.put(request, copy))
        }
        return response
      }).catch(async () => (await caches.match(request)) || Response.error())
    )
    return
  }

  if (url.pathname.startsWith('/api/')) return

  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match('/')))
    return
  }

  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached
      return fetch(request).then((response) => {
        if (response.ok && url.pathname.startsWith('/assets/')) {
          const copy = response.clone()
          caches.open(CACHE).then((cache) => cache.put(request, copy))
        }
        return response
      })
    })
  )
})
