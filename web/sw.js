const CACHE_NAME = "pulsedeck-v1";
const ASSETS = ["/", "/style.css", "/app.js", "/manifest.webmanifest", "/icons/icon_192.png", "/icons/icon_512.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith("/ws") || url.pathname.startsWith("/api") || url.pathname.startsWith("/cam")) {
    return;
  }
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
