/* Safety Prompt 서비스워커
   - 화면 파일(html·아이콘 등): 저장본을 먼저 씀 → 새 버전은 '업데이트' 승인 후에만 적용
   - 데이터(예보·실험결과·버전): 항상 최신을 먼저 받음 */
const CACHE = "safetyprompt-shell";
const SHELL = ["./", "index.html", "app.html", "start.html", "update.js", "manifest.webmanifest",
  "icons/icon-192.png", "icons/icon-512.png", "icons/apple-touch-icon.png", "icons/favicon.png"];
const LIVE = /(forecast\.json|results\.csv|experiment\.json|version\.json)$/;
const fresh = req => fetch(req.url, { cache: "no-cache", credentials: "same-origin" });

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => Promise.all(SHELL.map(u =>
    fetch(u, { cache: "no-cache" }).then(r => r.ok && c.put(u, r)).catch(() => {})))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("message", e => {
  if (e.data === "refresh") {
    e.waitUntil(caches.delete(CACHE).then(() => caches.open(CACHE)).then(c => Promise.all(SHELL.map(u =>
      fetch(u, { cache: "reload" }).then(r => r.ok && c.put(u, r)).catch(() => {}))))
      .then(() => e.source && e.source.postMessage("refreshed")));
  }
});
self.addEventListener("fetch", e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;
  if (LIVE.test(url.pathname)) {
    e.respondWith(fresh(req).then(res => {
      if (res.ok) { const c = res.clone(); caches.open(CACHE).then(x => x.put(url.pathname, c)); }
      return res;
    }).catch(() => caches.match(url.pathname)));
    return;
  }
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(hit => hit || fresh(req).then(res => {
    if (res.ok) { const c = res.clone(); caches.open(CACHE).then(x => x.put(req, c)); }
    return res;
  }).catch(() => caches.match("app.html"))));
});
