/* Z9 Control Center — Registers the service worker, so that Z9 can be installed as an app. */
(() => {
  "use strict";

  function boot() {
    try {
      if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
        navigator.serviceWorker.register("/sw.js").catch(() => {});
      }
    } catch (_) {}
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
