/* Network-first for freshness; full offline packs are downloaded explicitly in the UI. */
const SCOPE = new URL(self.registration.scope);
const PREFIX = `morad-persian-dictionary-${encodeURIComponent(SCOPE.pathname)}-v`;
const CACHE = PREFIX + "6";
const SHELL = ["./", "./index.html", "./manifest.webmanifest", "./icon.svg", "./benign-monster-octopus.png", "./data/manifest.json"];
const ASSETS = new Set(["index.html", "manifest.webmanifest", "icon.svg", "benign-monster-octopus.png", "cover.png", "sw.js"]);
self.addEventListener("install", event => {
  // Updates wait for the UI's explicit Update & Reload (or all old clients to close).
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith(PREFIX) && k !== CACHE && /^\d+$/.test(k.slice(PREFIX.length))).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("message", event => {
  if (event.data && event.data.type === "SKIP_WAITING") event.waitUntil(self.skipWaiting());
});
self.addEventListener("fetch", event => {
  const req = event.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== SCOPE.origin || !url.pathname.startsWith(SCOPE.pathname)) return;
  const relative = url.pathname.slice(SCOPE.pathname.length);
  const navigation = req.mode === "navigate" && (relative === "" || relative === "index.html");
  const asset = ASSETS.has(relative) || /^data\/(?:manifest\.json|(?:index|entries|thesaurus)\/[a-zA-Z0-9_-]+\.json)$/.test(relative);
  if (!navigation && (!asset || url.search)) return;
  // An explicit pack download owns its required durable write in the page;
  // this worker still serves the identical network response or cached fallback.
  const packOwnsWrite = !navigation && asset && req.headers.get("X-Dictionary-Offline-Pack") === "1";
  const key = navigation ? new URL("index.html", SCOPE).href : (packOwnsWrite ? url.href : req);
  event.respondWith((async () => {
    let cache;
    try { cache = await caches.open(CACHE); } catch (_) { /* Network remains usable without storage. */ }
    try {
      const response = await fetch(req);
      if (response.ok && cache && !packOwnsWrite) {
        try { await cache.put(key, response.clone()); } catch (_) { /* Quota errors must not discard a valid response. */ }
      }
      return response;
    } catch (err) {
      if (cache) {
        const cached = await cache.match(key);
        if (cached) return cached;
      }
      return Response.error();
    }
  })());
});
