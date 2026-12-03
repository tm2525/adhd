// App shell: cache-first. Digests: network-first, falling back to the last copy so the
// latest week can be read offline. GitHub API calls (ratings) are never cached.
const CACHE = 'lit-radar-v2';
const SHELL = ['./index.html', './manifest.webmanifest', './sample.json', './icon.svg',
               './icon-180.png', './icon-192.png', './icon-512.png', './icon-maskable-512.png'];
self.addEventListener('install', e => e.waitUntil(
  caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('lit-radar-') && k !== CACHE)
    .map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  const networkFirst = req.mode === 'navigate' || url.pathname.includes('/digests/');
  if (networkFirst) {
    e.respondWith(fetch(req).then(res => {
      if (res.ok) { const copy = res.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put(req, copy))); }
      return res;
    }).catch(() => caches.match(req).then(r => r || (req.mode === 'navigate' ? caches.match('./index.html') : Response.error()))));
  } else {
    e.respondWith(caches.match(req).then(r => r || fetch(req)));
  }
});
