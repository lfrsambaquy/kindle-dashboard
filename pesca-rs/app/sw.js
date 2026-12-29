// Newest files when the signal is good; the saved copy after 4 seconds or offline. Only this app's own files.
const CACHE = "pesca-rs", FILES = ["./", "app.js", "lib.js", "map.js", "style.css", "ponds.json", "spots.json", "species.json", "rules.json", "weather.json",
  "manifest.json", "icon.png", "vendor/leaflet.js", "vendor/leaflet.css", "vendor/suncalc.js"];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET" || !e.request.url.startsWith(self.registration.scope)) return;
  const net = fetch(e.request).then(async r => {
    if (r.ok) await (await caches.open(CACHE)).put(e.request, r.clone());
    return r;
  });
  e.waitUntil(net.catch(() => {}));
  const slow = new Promise(ok => setTimeout(ok, 4000)).then(() => caches.match(e.request));
  e.respondWith(Promise.race([net, slow]).then(r => r || net).catch(async err => {
    const hit = await caches.match(e.request);
    if (hit) return hit;
    throw err;
  }));
});
