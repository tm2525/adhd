// App shell only: cache-first, refreshed in the background (always revalidated with the server,
// so a new version is picked up on the next open instead of after the host's 10-minute cache). Health data lives in IndexedDB and
// requests to Oura are cross-origin, so neither is ever handled or stored here.
const CACHE = 'health-hub-v8';
const SHELL = ['./', './index.html', './manifest.webmanifest', './icon.svg', './icon-180.png', './icon-192.png',
               './icon-512.png', './icon-maskable-512.png', './oura-relay-worker.js'];
self.addEventListener('install', e => e.waitUntil(
  caches.open(CACHE).then(c => c.addAll(SHELL.map(u => new Request(u, {cache: 'reload'})))).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('health-hub-') && k !== CACHE)
    .map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  e.respondWith(caches.open(CACHE).then(async c => {
    const hit = await c.match(req, {ignoreSearch: true});
    const net = fetch(req, {cache: 'no-cache'}).then(res => { if (res.ok) c.put(req, res.clone()); return res; })
      .catch(() => hit || (req.mode === 'navigate' ? c.match('./index.html') : Response.error()));
    if (hit) { e.waitUntil(net.catch(() => {})); return hit; }
    return net;
  }));
});
