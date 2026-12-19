const cacheName = 'netra-capture';
const shell = '/index.html';

self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

self.addEventListener('fetch', event => {
  const {request} = event;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (request.mode === 'navigate' && url.pathname === '/health-worker') {
    event.respondWith((async () => {
      try {
        return await fetch(request);
      } catch (error) {
        const cache = await caches.open(cacheName);
        const saved = await cache.match(shell);
        if (saved) return saved;
        throw error;
      }
    })());
  } else if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/brand/') || url.pathname.startsWith('/alerts/') ||
             url.pathname === '/favicon.svg' || url.pathname === '/manifest.webmanifest') {
    event.respondWith((async () => {
      const cache = await caches.open(cacheName);
      // A module preload and the setup fetch can send different Origin headers.
      // The cache contains only public, same-origin build assets.
      return (await cache.match(url.pathname, {ignoreVary: true})) || fetch(request);
    })());
  }
});
