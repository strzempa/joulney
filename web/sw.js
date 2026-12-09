// App shell cache: same-origin files come from the network first (revalidated, so the page, app.js and the
// engine never mix versions after a deploy) and from the cache only when offline.
// Live data (routes, weather, prices) is cached by the page itself with per-source TTLs.
const SHELL = "joulney-shell-v3";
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
    try {
      // a navigation request cannot be re-created with options, so fetch its URL instead
      const req = e.request.mode === "navigate" ? new Request(url.href, { cache: "no-cache" })
        : new Request(e.request, { cache: "no-cache" });
      const res = await fetch(req);
      if (res.ok) cache.put(e.request, res.clone());
      return res;
    } catch (err) {
      const cached = await cache.match(e.request);
      if (cached) return cached;
      throw err;
    }
  }));
});
