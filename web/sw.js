// App shell cache: same-origin files are served from cache and refreshed in the background.
// Live data (routes, weather, prices) is cached by the page itself with per-source TTLs.
const SHELL = "joulney-shell-v2";
const ASSETS = ["./", "index.html", "app.js", "style.css", "manifest.webmanifest", "icons/icon.svg", "icons/icon-192.png", "fonts/overpass-latin.woff2", "fonts/overpass-latin-ext.woff2"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(
    keys.filter((k) => k.startsWith("joulney-shell-") && k !== SHELL).map((k) => caches.delete(k)),
  )).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.includes("/__data/")) return;
  e.respondWith(caches.open(SHELL).then(async (cache) => {
    const cached = await cache.match(e.request);
    const fresh = fetch(e.request).then((res) => {
      if (res.ok) cache.put(e.request, res.clone());
      return res;
    }).catch(() => cached);
    return cached || fresh;
  }));
});
