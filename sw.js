/* Z9 Control Center — PWA Service Worker — lightweight network-first shell cache + Web Push */
const CACHE_NAME = "z9-shell-3";  // a new name makes every browser drop the files it kept under the old one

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

// One copy of each file: a file with a new fingerprint (?v=) takes the place of the old one.
async function keep(req, resp) {
  const cache = await caches.open(CACHE_NAME);
  if (new URL(req.url).searchParams.has("v")) {
    if (await cache.match(req)) return;
    for (const old of await cache.keys(req, { ignoreSearch: true })) await cache.delete(old);
  }
  await cache.put(req, resp);
}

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
    u.pathname === "/secret-share.html" ||
    u.pathname.startsWith("/status") ||
    u.pathname.startsWith("/guest-wifi/")
  ) return;
  event.respondWith(
    fetch(req)
      .then((resp) => {
        if (resp && resp.ok && resp.type === "basic") {
          event.waitUntil(keep(req, resp.clone()).catch(() => {}));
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
  const opts = {
    body: data.body || data.message || "",
    icon: "/svg/z9-logo.svg",
    tag: data.tag || "lannoc-alert",
    requireInteraction: !!data.requireInteraction,
    data: {
      url: data.url || "/mobile",
      kind: data.kind || "",
      approvalId: data.approvalId || "",
      actionToken: data.actionToken || "",
      failedText: data.failedText || "",
    },
  };
  if (Array.isArray(data.actions) && data.actions.length) {
    opts.actions = data.actions.slice(0, 2);
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "Z9 Control Center Alert", opts)
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const d = event.notification.data || {};
  const action = event.action || "";
  if ((action === "approve" || action === "deny") && d.approvalId && d.actionToken) {
    event.waitUntil(
      fetch("/api/v62/webpush/action", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: d.approvalId,
          kind: d.kind || "",
          decision: action,
          token: d.actionToken,
        }),
      }).then((r) => r.json().catch(() => ({}))).then((res) => {
        if (!res || res.ok === false) {
          return self.registration.showNotification("Z9 Control Center", {
            body: d.failedText || (res && res.error) || "Your answer was not saved. Open Z9 to decide.",
            icon: "/svg/z9-logo.svg",
            tag: "z9-action-err",
            data: { url: d.url || "/mobile" },
          });
        }
      }).catch(() => {
        if (self.clients.openWindow) return self.clients.openWindow(d.url || "/mobile");
      })
    );
    return;
  }
  const targetUrl = d.url || "/mobile";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const c of clients) {
        if (c.url.includes(targetUrl) && "focus" in c) return c.focus();
      }
      if (self.clients.openWindow) return self.clients.openWindow(targetUrl);
    })
  );
});
