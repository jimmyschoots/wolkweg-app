// Wolkweg: ontvangt meldingen en opent het juiste scherm.
const CACHE = 'wolkweg-2';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || new URL(e.request.url).origin !== location.origin) return;
  // altijd eerst bij de site navragen of er een nieuwe versie is
  e.respondWith(fetch(e.request.url, { cache: 'no-cache', credentials: 'same-origin' }).then(r => {
    if (r.ok) { const c = r.clone(); e.waitUntil(caches.open(CACHE).then(k => k.put(e.request, c))); }
    return r;
  }).catch(() => caches.match(e.request, { ignoreSearch: true }).then(r => r || Response.error())));
});
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data.json(); } catch (x) {}
  // iPhone eist dat elke push een zichtbare melding geeft. Elke melding een eigen label: met hetzelfde
  // label vervangt de telefoon een oude melding zonder geluid of banner.
  const tijd = d.tijd || Date.now(), tag = 'wolkweg-' + tijd;
  e.waitUntil(self.registration.showNotification(d.titel || 'Wolkweg', {
    body: d.tekst || 'Er is nieuws over de zon.', icon: 'icoon-192.png', tag,
    data: { scherm: d.scherm || 'klaar', tijd, test: !!d.test }
  }).then(async () => {
    // oude meldingen opruimen: die kloppen toch niet meer
    try { (await self.registration.getNotifications()).forEach(n => { if (n.tag !== tag) n.close(); }); } catch (x) {}
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const d = e.notification.data || {};
  const u = new URL('./', self.registration.scope);
  u.search = new URLSearchParams({ s: d.scherm, t: d.tijd, test: d.test ? 1 : 0 });
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async ws => {
    const w = ws.find(x => x.url.startsWith(self.registration.scope));
    if (w) { w.postMessage(d); try { return await w.focus(); } catch (x) {} }
    return self.clients.openWindow(u.href);
  }));
});
