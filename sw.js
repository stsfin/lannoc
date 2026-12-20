/* Z9 Control Center v5.19 PWA Service Worker — lightweight network-first shell cache + Web Push */
const CACHE_NAME = "z9-cc-v519-shell";

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const u = new URL(req.url);
  if (
    u.pathname.startsWith("/api/") ||
    u.pathname === "/metrics" ||
    u.pathname === "/topology.json" ||
    u.pathname === "/topology-data.js" ||
    u.pathname === "/setup.html" ||
    u.pathname.startsWith("/status") ||
    u.pathname.startsWith("/guest-wifi/")
  ) return;
  event.respondWith(
    fetch(req)
      .then((resp) => {
        if (resp && resp.ok && resp.type === "basic") {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((c) => c.put(req, clone)).catch(() => {});
        }
        return resp;
      })
      .catch(() => caches.match(req))
  );
});

self.addEventListener("push", (event) => {
  let data = { title: "Z9 Control Center Alert", body: "New network event" };
  try {
    if (event.data) data = Object.assign(data, event.data.json());
  } catch (_) {
    try { if (event.data) data.body = event.data.text(); } catch (__) {}
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "Z9 Control Center Alert", {
      body: data.body || data.message || "",
      icon: "/svg/z9-logo.svg",
      tag: data.tag || "lannoc-alert",
      data: { url: data.url || "/mobile" },
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || "/mobile";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const c of clients) {
        if (c.url.includes(targetUrl) && "focus" in c) return c.focus();
      }
      if (self.clients.openWindow) return self.clients.openWindow(targetUrl);
    })
  );
});
