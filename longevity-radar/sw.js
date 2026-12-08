// App shell and curated data: cache-first, refreshed in the background.
// Europe PMC requests are cross-origin and are never handled here: the page keeps its own
// copy of the last results and falls back to data/snapshot.json when offline.
const CACHE = 'longevity-radar-v2';
const SHELL = ['./index.html', './manifest.webmanifest', './icon.svg', './icon-180.png', './icon-192.png',
               './icon-512.png', './icon-maskable-512.png', './data/topics.json', './data/interventions.json',
               './data/peptides.json', './data/people.json', './data/stocks.json', './data/snapshot.json'];
self.addEventListener('install', e => e.waitUntil(
  caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('longevity-radar-') && k !== CACHE)
    .map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  // Stale-while-revalidate: answer from cache at once, update the copy for next time.
  e.respondWith(caches.open(CACHE).then(async c => {
    const hit = await c.match(req, {ignoreSearch: true});
    const net = fetch(req).then(res => { if (res.ok) c.put(req, res.clone()); return res; })
      .catch(() => hit || (req.mode === 'navigate' ? c.match('./index.html') : Response.error()));
    if (hit) { e.waitUntil(net.catch(() => {})); return hit; }
    return net;
  }));
});
