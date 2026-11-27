// Z-Image Studio service worker: only makes the app installable. It caches nothing and
// passes every request straight to the local server, so the UI never shows stale data.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});
