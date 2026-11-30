// Service worker da página de aplicações (web e app Android).
// Guarda só o front (HTML, JS, CSS, manifest e ícones), que é o mesmo para todos: rede primeiro,
// cache se cair. A lista (/api/apps) é por pessoa e nunca passa pelo cache daqui; a última lista
// boa fica no localStorage do app.js.
// Versão: mude a cada troca deste arquivo ou da CSP dele; o navegador só reinstala se os bytes mudarem.
const VERSION = "2026-11-30.2";
const CACHE = "apps-shell-" + VERSION;
const SHELL = [
  "/",
  "/app.js",
  "/app.css",
  "/manifest.webmanifest",
  "/icon-192.png",
  "/icon-512.png",
  "/icon-maskable-512.png",
  "/apple-touch-icon.png",
  "/icons/ui/external-link.svg",
  "/icons/ui/chevron-right.svg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  const path = req.mode === "navigate" ? "/" : url.pathname;
  if (!SHELL.includes(path)) return; // /api/apps e o resto: direto à rede
  event.respondWith(
    fetch(req)
      .then((resp) => {
        if (resp.ok) {
          const copy = resp.clone();
          caches.open(CACHE).then((c) => c.put(path, copy));
        }
        return resp;
      })
      .catch(() => caches.match(path).then((hit) => hit || Response.error()))
  );
});
